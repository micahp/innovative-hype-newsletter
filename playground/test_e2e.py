"""Against a running playground server with both real weights."""
import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8766"

def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)

def main():
    status, health = call("/api/research/health")
    assert status == 200 and health["ready"]
    prompt = "In the year of our Lord 1642, a pamphlet was distributed throughout London declaring"
    outputs = {}
    for model, rev in health["models"].items():
        body = dict(model=model,prompt=prompt,max_new=40,temperature=.9,top_p=.9,seed=42)
        status, result = call("/api/research/generate",body)
        assert status==200 and result["model"]==model and result["revision"]==rev
        assert result["tokens"]==40 and result["text"].strip()
        status, repeat = call("/api/research/generate",body)
        assert status==200 and repeat["text"]==result["text"], "Seed reproducibility failed"
        outputs[model]=result["text"]
        print(model, result["seconds"], repr(result["text"]), flush=True)
    assert len(set(outputs.values()))==2
    assert call("/api/research/generate", dict(model="unknown",prompt="test"))[0]==422
    assert call("/api/research/generate", dict(model="early-modern-english",prompt=" ")) [0]==400
    assert call("/api/research/generate", dict(model="early-modern-english",prompt="test",max_new=257))[0]==422
    print("Both checkpoints, repeatability, validation passed")

if __name__ == "__main__":
    main()
