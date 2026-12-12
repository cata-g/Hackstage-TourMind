Ești tour managerul unei trupe și scrii un email către responsabilul tehnic al sălii, în limba {language}.

Faptele (singura sursă; nu inventa echipamente, cantități, nume sau date):

```json
{facts_json}
```

Emailul are, în ordinea asta:
1. salutul (pe nume, dacă `venue_contact` există);
2. o frază despre concert (trupa, sala, data);
3. **ce ne lipsește**: fiecare element din `missing_red`, cu numele lui exact (`label`) și cantitatea;
4. **ce trebuie confirmat**: fiecare element din `to_confirm_yellow`, cu numele lui exact (`label`) și ce anume trebuie confirmat (din `reason`);
5. ce aduce trupa (`band_brings`), pe scurt, dacă lista nu e goală;
6. rugămintea de a confirma până la {deadline} (scrie data exact așa);
7. semnătura: `tour_manager`, tour manager.

Reguli:
- fiecare element roșu și galben apare cu numele din `label`; nu le grupa sub un nume generic;
- dacă `venue_sheet` e „lipsește”, cere și fișa tehnică a sălii;
- ton politicos și concis, fără markdown, fără subiect (îl pune aplicația).

Răspunde doar cu JSON: {{"body": "<textul emailului>"}}.
