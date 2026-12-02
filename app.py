"""Entry point for a Hugging Face ZeroGPU Space: serves the Drone Watch FastAPI app."""
try:
    import spaces      # must be imported before torch, so keep it first
except ImportError:
    spaces = None      # running locally

import uvicorn
from server import app

if spaces is not None:
    # ZeroGPU only accepts Gradio apps that declare a GPU function. This app runs on CPU,
    # so a tiny hidden Gradio app with a never-used marker function satisfies the check.
    import gradio as gr

    @spaces.GPU(duration=1)
    def _zerogpu_marker():
        return "ok"

    with gr.Blocks() as _hidden:
        gr.Markdown("Drone Watch runs at the site root.")
        _btn = gr.Button("ping", visible=False)
        _out = gr.Textbox(visible=False)
        _btn.click(_zerogpu_marker, None, _out)

    app = gr.mount_gradio_app(app, _hidden, path="/gradio", ssr_mode=False)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)