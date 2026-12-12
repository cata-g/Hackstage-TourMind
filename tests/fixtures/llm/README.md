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
| `rid_extract_artistx.json` | cerințele rider-ului de test, câte una pe rândul din input list, plus DI-ul de rezervă (21 §5.1) | scris de mână din `rider_artistx_2027.pdf`, cum răspunde modelul: nume ca în rider, fără unire |
| `rid_email_cluj.json` | emailul către Hala Someș: cele 2 elemente roșii și cele 2 galbene, termenul 20.02.2027 (21 §5.4) | scris de mână din rezultatul pentru Hala Someș (D02 §4) |
