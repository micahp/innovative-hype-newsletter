"""CPU inference for the published custom RWKV-7 training architecture.

No embedding ln0: train/model.py in micahp/ai-research uses raw embeddings.
The recurrent state is [head, value channel, key channel], in float32.
"""
import hashlib
import math
import os
from pathlib import Path
import urllib.request
import importlib.resources

import torch
import torch.nn.functional as F
from rwkv.rwkv_tokenizer import TRIE_TOKENIZER

MODELS = {
    "early-modern-english": (
        "92c6253dd48178d2129b744cc1bff09e91ded7ae",
        "0b6f05d805a31db03016cd1e0380abb059397ddd62c37575b20a0e296e28e3f2",
    ),
    "vintage-english": (
        "d4c1677d9bc9a9ed737dc15fd296a520d0b59deb",
        "fae2fd4d4fabbf1dfba958a0ecdf8cd0692fecba6f6f9ad0ea1db99645327f1c",
    ),
}
C, H, N, L = 640, 10, 64, 12
CONTEXT = 1024
MAX_NEW = 256


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checkpoint(model_id, directory):
    rev, expected = MODELS[model_id]
    path = Path(directory) / (model_id + ".pth")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".pth.part")
        url = f"https://huggingface.co/geoppls/rwkv7-147m-{model_id}/resolve/{rev}/model.pth"
        with urllib.request.urlopen(url, timeout=120) as response, tmp.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        if digest(tmp) != expected:
            raise RuntimeError(f"Checkpoint hash mismatch: {tmp}")
        tmp.replace(path)
    if digest(path) != expected:
        raise RuntimeError(f"Checkpoint hash mismatch: {path}")
    return path


class Model:
    def __init__(self, path):
        raw = torch.load(path, map_location="cpu", weights_only=True)
        if len(raw) != 400 or sum(v.numel() for v in raw.values()) != 147439360:
            raise ValueError("Unexpected checkpoint architecture")
        self.weights = {k: v.float().contiguous() for k, v in raw.items()}

    def initial_state(self):
        return [(torch.zeros(C), torch.zeros(H, N, N), torch.zeros(C)) for _ in range(L)]

    @torch.inference_mode()
    def step(self, token, state):
        p = self.weights
        x = p["emb.weight"][token]
        new_state = []
        for i, (prev_att, memory, prev_ffn) in enumerate(state):
            prefix = f"blocks.{i}."
            def w(name):
                return p[prefix + name]
            z = F.layer_norm(x, (C,), w("ln1.weight"), w("ln1.bias"))
            def mix(name):
                return z + (prev_att - z) * w("att.x_" + name).reshape(C)
            r = F.linear(mix("r"), w("att.receptance.weight"))
            decay = torch.exp(-math.exp(-0.5) * torch.sigmoid(
                w("att.w0").reshape(C) + torch.tanh(mix("w") @ w("att.w1")) @ w("att.w2")))
            k = F.linear(mix("k"), w("att.key.weight"))
            v = F.linear(mix("v"), w("att.value.weight"))
            if i == 0:
                v_first = v
            else:
                v = v + (v_first - v) * torch.sigmoid(
                    w("att.v0").reshape(C) + mix("v") @ w("att.v1") @ w("att.v2"))
            a = torch.sigmoid(w("att.a0").reshape(C) + mix("a") @ w("att.a1") @ w("att.a2"))
            g = torch.sigmoid(mix("g") @ w("att.g1")) @ w("att.g2")
            kk = F.normalize((k * w("att.k_k").reshape(C)).reshape(H, N), dim=-1)
            k = (k * (1 + (a - 1) * w("att.k_a").reshape(C))).reshape(H, N)
            v, r, a = (t.reshape(H, N) for t in (v, r, a))
            # Rank-one state update: memory @ (-kk outer kk*a).
            memory = (memory * decay.reshape(H, 1, N)
                      + (memory @ (-kk).unsqueeze(-1)) * (kk * a).unsqueeze(1)
                      + v.unsqueeze(-1) * k.unsqueeze(1))
            out = (memory @ r.unsqueeze(-1)).reshape(1, C)
            out = F.group_norm(out, H, w("att.ln_x.weight"), w("att.ln_x.bias"), eps=64e-5).reshape(H,N)
            out = out + (r * k * w("att.r_k")).sum(-1, keepdim=True) * v
            x = x + F.linear(out.flatten() * g, w("att.output.weight"))
            u = F.layer_norm(x, (C,), w("ln2.weight"), w("ln2.bias"))
            f = u + (prev_ffn - u) * w("ffn.x_k").reshape(C)
            x = x + F.linear(F.relu(F.linear(f, w("ffn.key.weight"))).square(), w("ffn.value.weight"))
            new_state.append((z, memory, u))
        logits = F.linear(F.layer_norm(x, (C,), p["ln_out.weight"], p["ln_out.bias"]), p["head.weight"])
        return logits, new_state


class Engine:
    def __init__(self, directory=None):
        torch.set_num_threads(int(os.getenv("IH_TORCH_THREADS", "2")))
        self.directory = directory or os.getenv("IH_MODEL_DIR", str(Path.home() / ".cache/ih-playground"))
        self.tokenizer = TRIE_TOKENIZER(str(importlib.resources.files("rwkv") / "rwkv_vocab_v20230424.txt"))
        self.models = {}

    def preload(self):
        for name in MODELS:
            self.models[name] = Model(checkpoint(name, self.directory))

    def generate(self, model_id, prompt, max_new, temperature, top_p, seed):
        ids = self.tokenizer.encode(prompt)
        if not ids or len(ids) + max_new > CONTEXT:
            raise ValueError(f"Prompt and maximum continuation must fit {CONTEXT} tokens.")
        model = self.models[model_id]
        state = model.initial_state()
        for token in ids:
            logits, state = model.step(token, state)
        generated = []
        rng = torch.Generator().manual_seed(seed)
        # Only tokenizer-defined IDs plus EOS are valid.
        valid = torch.zeros(65536, dtype=torch.bool)
        valid[list(self.tokenizer.idx2token)] = True
        valid[0] = True
        for n in range(max_new):
            logits = logits.masked_fill(~valid, -torch.inf)
            if temperature == 0:
                token = int(logits.argmax())
            else:
                sorted_probs, indices = torch.softmax(logits / temperature, dim=-1).sort(descending=True)
                mask = sorted_probs.cumsum(0) - sorted_probs >= top_p
                sorted_probs[mask] = 0
                token = int(indices[torch.multinomial(sorted_probs, 1, generator=rng)].item())
            if token == 0:
                break
            generated.append(token)
            if n + 1 < max_new:
                logits, state = model.step(token, state)
        return {"text": self.tokenizer.decodeBytes(generated).decode("utf-8", errors="replace"),
                "tokens": len(generated), "prompt_tokens": len(ids),
                "model": model_id, "revision": MODELS[model_id][0], "seed": seed}
