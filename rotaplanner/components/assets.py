from dominate.tags import link, script, style
from dominate.util import raw
from pathlib import Path
from contextlib import contextmanager

from contextvars import ContextVar
from pathlib import Path

js_context: ContextVar[dict[str, Path | str]] = ContextVar("js_context", default={})
css_context: ContextVar[dict[str, Path | str]] = ContextVar("css_context", default={})


@contextmanager
def collect_assets(document_node):
    """
    Context manager to collect JS and CSS assets from form input components.
    """

    # Initialize new contexts for this block
    js_reset = js_context.set({})
    css_reset = css_context.set({})

    try:
        yield  # Execute the block of code within this context
    finally:
        # Collect the assets from the current context
        collected_js = js_context.get()
        collected_css = css_context.get()

        # Restore the old context
        js_context.reset(js_reset)
        css_context.reset(css_reset)

        # Add collected assets to the document node
        if collected_css:

            for css in collected_css.values():
                if isinstance(css, Path):
                    document_node.head.add(style(raw(css.read_text())))
                else:
                    document_node.head.add(link(rel="stylesheet", href=css))

        if collected_js:

            for js, as_module in collected_js.values():
                if isinstance(js, Path):
                    args = {"type": "module"} if as_module else {}
                    document_node.head.add(script(raw(js.read_text()), **args))
                else:
                    document_node.head.add(script(src=js, **args))


def register_asset(
    name, js: Path | str = None, css: Path | str = None, as_module=False
):
    """
    Register JS and/or CSS assets for the current context.
    """
    if js:
        current_js = js_context.get()
        current_js[name] = (js, as_module)
        js_context.set(current_js)

    if css:
        current_css = css_context.get()
        current_css[name] = css
        css_context.set(current_css)
