# Răspunsuri înregistrate pentru `FakeLLM` (T00 §3)

Un fișier = un răspuns al modelului, în formatul salvat de modul demo (`DEMO_MODE=1`, `LLM_CACHE_DIR`):

```json
{"prompt_version": "setlist_v1", "model": "claude-opus-5-5", "recorded_at": "…", "prompt": "…", "response": {…}}
```

În teste: `FakeLLM.recorded("tr_setlist_brasov")`. Ca să înlocuiești un fișier cu o rulare reală, rulezi scenariul
o dată cu `DEMO_MODE=1` și copiezi aici fișierul `<hash>.json` din `LLM_CACHE_DIR`, cu un nume care spune ce conține.

| Fișier | Ce e | Proveniență |
|---|---|---|
| `tr_setlist_brasov.json` | propunerea de setlist pentru Brașov (23 §8) | scris de mână din studiul de caz |
| `tr_post_brasov.json` | postarea pentru Brașov (23 §9) | scris de mână din studiul de caz |
