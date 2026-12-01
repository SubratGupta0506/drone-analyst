# AI Usage Log

| Date | Tool | What I asked | What AI produced | What I changed |
|------|------|--------------|------------------|----------------|
| 1 Dec | Claude.ai | Action plan | Plan for all phases | Saved to docs/ |
| 1 Dec | Claude.ai | Feature spec | Draft spec with value, 3 requirements, assumptions | Changed night hours to 21:00-05:00, loitering to 3 frames in 15 min, added HIGH/MEDIUM/LOW severity to R1, added multi-drone to out of scope |
| 1 Dec | Gemini + ChatGPT | Architecture critique | 8-point critiques from each | Accepted 6 points (index_status, SQL vs vector split, sliding window, highest severity, LLM not deciding alerts, optional agent); rejected DuckDB rewrite and SQLite lock concern |
| 1 Dec | Gemini + ChatGPT | Generated sample_data.json; debugged check_data.py path error | 50-frame JSON; path fix using __file__ | Hand-wrote bad_data.json with invalid timestamps (25:99, 25:101, 90:00), missing time field, empty description, shortened location ("Garage" to "Gar"), and altitude changed from 20m to 0m to test validation |
