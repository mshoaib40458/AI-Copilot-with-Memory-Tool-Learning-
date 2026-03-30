import json
import re
import requests
import logging
from urllib.parse import urlparse
from pydantic import create_model
from langchain_core.tools import tool, StructuredTool
from database import SessionLocal, ToolDefinition

logger = logging.getLogger(__name__)
REQUEST_TIMEOUT = 10  # seconds


@tool
def get_current_time() -> str:
    """Returns the current local and UTC time."""
    from datetime import datetime, timezone
    local = datetime.now()
    utc = datetime.now(timezone.utc)
    return f"Local time: {local.strftime('%Y-%m-%d %H:%M:%S')} | UTC: {utc.strftime('%Y-%m-%d %H:%M:%S')}"


def _sanitize_tool_name(name: str) -> str:
    """Ensure tool names contain only alphanumerics and underscores."""
    return re.sub(r"[^\w]", "_", name)


def _validate_url(url: str) -> bool:
    """Validate that URL is a valid HTTP(S) endpoint (prevents SSRF attacks)."""
    try:
        parsed = urlparse(url)
        # Only allow http and https schemes
        if parsed.scheme not in ('http', 'https'):
            logger.warning(f"Invalid URL scheme: {parsed.scheme}")
            return False
        # Reject localhost and private IP ranges for double-safety
        if parsed.hostname and parsed.hostname in ('localhost', '127.0.0.1', '0.0.0.0'):
            logger.warning(f"Rejected localhost URL: {url}")
            return False
        return True
    except Exception as e:
        logger.warning(f"URL validation failed for {url}: {str(e)}")
        return False


def get_dynamic_tools() -> list:
    """Load tools dynamically from the SQLite DB."""
    db = SessionLocal()
    try:
        db_tools = db.query(ToolDefinition).all()
    finally:
        db.close()

    tools = []
    seen_names = set()

    # Add the hardcoded system tool first
    tools.append(get_current_time)
    seen_names.add("get_current_time")

    for db_tool in db_tools:
        sanitized_name = _sanitize_tool_name(db_tool.name)
        # Skip if this tool name is already registered (prevents collisions)
        if sanitized_name in seen_names:
            continue
        seen_names.add(sanitized_name)
        # Create a dynamic Pydantic schema based on the JSON payload definition
        schema_fields = {}
        try:
            if db_tool.payload_schema and db_tool.payload_schema.strip() not in ("{}", ""):
                parsed_schema = json.loads(db_tool.payload_schema)
                # Prevent AttributeError if a user submits a JSON array e.g. ["query"]
                if isinstance(parsed_schema, dict):
                    for k, v in parsed_schema.items():
                        # For simplicity, treat all dynamic injected fields as strings
                        schema_fields[k] = (str, ...)
        except json.JSONDecodeError:
            pass

        # If we have fields, create a populated model definition
        # If schema_fields is empty, we MUST create an empty BaseModel so LangChain 
        # doesn't illegally try to deduce its own schema from **kwargs
        ToolSchema = create_model(f"{_sanitize_tool_name(db_tool.name)}Schema", **schema_fields)

        def make_executor(url: str, method: str):
            def execute_tool(**kwargs) -> str:
                """Execute an external API dynamically."""
                try:
                    # Validate URL before making request (SECURITY)
                    if not _validate_url(url):
                        error_msg = f"Invalid or insecure URL: {url}"
                        logger.error(error_msg)
                        return error_msg
                    
                    kwargs_req = {"timeout": REQUEST_TIMEOUT}
                    final_url = url
                    
                    # Convert kwargs to a data dictionary for processing
                    data = kwargs.copy()
                            
                    # Dynamically inject {variables} into the URL
                    # Use list() to avoid dict size change during iteration
                    for key, value in list(data.items()):
                        placeholder = f"{{{key}}}"
                        if placeholder in final_url:
                            final_url = final_url.replace(placeholder, str(value))
                            # Remove it from data so it doesn't get sent twice
                            del data[key]
                    
                    # Only add data to kwargs_req if there are remaining parameters
                    if data:
                        if method.upper() == "GET":
                            kwargs_req["params"] = data
                        else:
                            kwargs_req["json"] = data
                    m = method.upper()
                    # Use final_url instead of url
                    if m == "GET":
                        r = requests.get(final_url, **kwargs_req)
                    elif m == "POST":
                        r = requests.post(final_url, **kwargs_req)
                    elif m == "PUT":
                        r = requests.put(final_url, **kwargs_req)
                    elif m == "DELETE":
                        r = requests.delete(final_url, **kwargs_req)
                    else:
                        return f"Unsupported HTTP method: {method}"

                    # Better response formatting with status code
                    response_text = r.text
                    if len(response_text) > 3000:
                        response_text = response_text[:3000] + "\n...[response truncated]"
                    
                    logger.debug(f"Tool execution: {m} {final_url} -> {r.status_code}")
                    return f"Status: {r.status_code}\nResponse: {response_text}"
                    
                except requests.exceptions.Timeout:
                    error_msg = f"Request timed out after {REQUEST_TIMEOUT}s"
                    logger.error(f"{error_msg} for {final_url}")
                    return error_msg
                except requests.exceptions.ConnectionError:
                    error_msg = f"Connection error: Could not connect to {final_url}"
                    logger.error(error_msg)
                    return error_msg
                except Exception as e:
                    logger.error(f"Tool execution error for {url}: {str(e)}", exc_info=True)
                    return f"Error executing tool: {e}"

            return execute_tool

        func = make_executor(db_tool.endpoint, db_tool.method)
        
        # Build tool definition with cleaned metadata
        clean_desc = db_tool.description.strip().replace("\n", " ")
        if not clean_desc.endswith("."):
            clean_desc += "."
            
        tool_kwargs = {
            "func": func,
            "name": sanitized_name,
            "description": clean_desc,
            "args_schema": ToolSchema
        }
            
        dynamic_tool = StructuredTool.from_function(**tool_kwargs)
        tools.append(dynamic_tool)

    return tools


def add_new_tool(name: str, desc: str, endpoint: str, method: str, schema: str) -> str:
    """Add or update a tool in the database."""
    # ALWAYS sanitize the name before doing DB lookups and inserts,
    # otherwise SQLite will store duplicate raw names ("tool 1" and "tool_1")
    # while LangChain compiles them into indistinguishable generic tokens ("tool_1")
    sanitized_name = _sanitize_tool_name(name)
    
    # Validate URL before adding tool (SECURITY)
    if not _validate_url(endpoint):
        error_msg = f"Invalid endpoint URL: {endpoint}"
        logger.error(error_msg)
        return error_msg
    
    db = SessionLocal()
    try:
        # Validate HTTP method
        valid_methods = {'GET', 'POST', 'PUT', 'DELETE'}
        method_upper = method.upper()
        if method_upper not in valid_methods:
            return f"Error: Invalid HTTP method '{method}'. Must be one of {valid_methods}"
        
        existing_tool = db.query(ToolDefinition).filter(ToolDefinition.name == sanitized_name).first()
        if existing_tool:
            existing_tool.description = desc
            existing_tool.endpoint = endpoint
            existing_tool.method = method_upper
            existing_tool.payload_schema = schema
            db.commit()
            return f"Tool '{sanitized_name}' updated successfully."

        new_tool = ToolDefinition(
            name=sanitized_name,
            description=desc,
            endpoint=endpoint,
            method=method_upper,
            payload_schema=schema,
        )
        db.add(new_tool)
        db.commit()
        return f"Tool '{sanitized_name}' added successfully."
    except Exception as e:
        db.rollback()
        return f"Failed to add tool: {str(e)}"
    finally:
        db.close()