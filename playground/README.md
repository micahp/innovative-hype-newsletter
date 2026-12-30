# Historical language model playground

The public landing page is `web/research.html`, linked from the homepage.
The service is intentionally independent of the editorial pipeline and manual
card-verdict API. It does not require a GPU, external inference provider, or
API key. It loads the two actual published checkpoints on startup.

## Local test

From the repository root, with Python 3.11/3.12 on Linux:

```sh
python3 -m venv .playground-venv
.playground-venv/bin/pip install -r playground/requirements.txt
cd playground
../.playground-venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8766
```

First startup downloads ~563 MiB of weights into
`$IH_MODEL_DIR` (default `~/.cache/ih-playground`). Both checkpoint revisions
and SHA-256 hashes are pinned in `engine.py`. No weights are modified,
quantized, or committed. Each weighs approximately 282 MiB on disk and is
loaded as float32 for CPU inference; budget at least 2 GB of available RAM
and test latency on your production host. Startup fails if a checkpoint is
missing, corrupt, or incompatible.

Open http://127.0.0.1:8766/research.html. In another shell, run
`python3 playground/test_e2e.py` from the repository root against the service.
The test contacts the real API, not a mock. It checks both revisions,
deterministic seeded generations, and invalid input.

## Production rollout

The existing `scripts/deploy_site.sh` copies static pages to the public web root.
It does not start backend processes. Before exposing the new navigation link:

1. On the web host, install the playground environment as a dedicated,
   unprivileged service user, with a persistent model cache outside the web root.
2. Run the inference service using a service supervisor such as systemd:
   `WorkingDirectory=/path/to/repo/playground`;
   `ExecStart=/path/to/venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8766 --workers 1`.
   Set `IH_MODEL_DIR` to the dedicated persistent cache and
   `IH_TORCH_THREADS=2`. Set an appropriate memory/CPU budget for the host.
   Do not expose the raw port to the internet.
3. Configure the existing HTTPS virtual host for **only** the two
   `/api/research/` endpoints. If it uses Nginx, see `nginx-example.conf`
   (merge into the existing configuration; do not replace the virtual host).
   Apply body-size and rate limits; if behind Cloudflare, configure trusted
   client IP handling or impose an edge rate limit. Do not trust forwarded
   IP headers from arbitrary clients.
4. Test the service on localhost, then through the real HTTPS domain.
   Ensure health reports both pinned revisions and both checkpoints generate.
   Deploy the static page and homepage using the existing script only after
   these checks pass. Check the mobile and desktop live page.
5. Rollback: restore the previous static homepage from the existing deployment
   backup, remove the new proxy locations, and stop the dedicated service.
   Do not delete the model cache.

The API serializes inference (one active generation, 429 for concurrent
requests) and limits prompt + continuation to the training context of 1024
tokens. The user-facing UI never substitutes simulated output for failed
inference. This is a bounded research demo, not an unrestricted hosted LLM API.
If public demand exceeds host capacity, measure latency/load before scaling.

## Architecture compatibility

The original training implementation in
`micahp/ai-research/train/model.py` does not contain the upstream RWKV-7
embedding `blocks.0.ln0`. The generic RWKV package loader expects that key
and would either fail or change the model if it were fabricated.
`engine.py` preserves the training architecture and weights, implements
the RWKV-7 state recurrence in CPU float32, and uses the published RWKV
World tokenizer from the pinned `rwkv` package. The original training
generation path uses a BF16 CUDA kernel; exact token-for-token equivalence
with that path has not been established. Prompt continuations are not a
historical knowledge benchmark. They are exploratory research artifacts.
