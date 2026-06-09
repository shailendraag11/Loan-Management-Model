"""
Shared Jinja2 templates instance with custom filters and globals.
All routers import from here to get a consistent template environment.
"""
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.templating import _TemplateResponse
from starlette.requests import Request
import datetime
import os

# Create custom Jinja2 environment
jinja_env = Environment(
    loader=FileSystemLoader("app/templates"),
    autoescape=select_autoescape(["html", "xml"])
)

# Add globals
jinja_env.globals.update({
    "enumerate": enumerate,
    "now": datetime.datetime.now,
    "min": min,
    "max": max,
})

# Custom filter: format as INR currency
def format_inr(value):
    try:
        return f"₹{float(value):,.2f}"
    except (ValueError, TypeError):
        return "₹0.00"

jinja_env.filters["inr"] = format_inr


# Custom templates wrapper
class Templates:
    def __init__(self, env):
        self.env = env
    
    def TemplateResponse(self, name: str, context: dict, status_code: int = 200, headers=None, media_type=None, background=None):
        if not isinstance(context, dict):
            raise ValueError("context must be a dict")
        
        request = context.get("request")
        if request is None:
            raise ValueError("context must include a 'request' key")
        
        template = self.env.get_template(name)
        content = template.render(context)
        return _TemplateResponse(
            content,
            status_code=status_code,
            headers=headers,
            media_type=media_type,
            background=background
        )


templates = Templates(jinja_env)
