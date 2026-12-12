"""Tour Radar computations (PRD 23). Everything here is code, never the LLM.

- `calc`: sales pace, projection, break-even and the alert text (23 §5, §6), pure functions.
- `sales_csv`: parsing and upsert of the ticket sales CSV (TR-01).
- `access`: who may read the radar and who sees costs (01 §4, TR-09).
- `service`: loads concerts and sales from the database and assembles the API responses.
"""
