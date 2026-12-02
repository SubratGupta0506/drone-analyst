# Testing
 
## 1. Strategy
 
- **Unit tests** for each part: pipeline (parsing and validation), alert rules, SQLite index, semantic index.
- **Fake LLM** for the agent. A small class stands in for the Groq model and walks through the real tool-calling loop, so the suite needs no network and no API key.
- **Scale test** with 5,000 synthetic frames through the extractor, alert engine and database.
- **No real data is touched.** Database tests use in-memory SQLite, semantic tests use pytest's temporary folders, and the agent tests only read `data/drone.db`.
- Rules that depend on night hours read them from `CONFIG` in `src/alerts.py` rather than hardcoding them.
- **Sensitivity check:** a rule was broken on purpose to confirm the tests can fail (section 7).
## 2. How to run
 
```bash
pytest -v -m "not slow"     # fast tests, about 30 seconds
pytest -v -s -m slow        # embedding model and scale tests, about 70 seconds
pytest -v -s -k T19         # scale numbers only
 
# Optional live test (needs a real GROQ_API_KEY in .env)
set RUN_LIVE_TESTS=1
pytest -v -m live
```
 
Agent tests that read the real database need `python src/main.py` to have been run once. They skip otherwise.
 
## 3. Results
 
| Run | Result |
|---|---|
| Fast (`-m "not slow"`) | 59 passed, 1 skipped (live test), 9 deselected, about 105.72 s |
| Slow (`-m slow`) | 9 passed, about 77.33 s |
 
Screenshot of the fast run: `docs/pytest_screenshot.png`
 
## 4. Test table
 
| Area | Test function | What it checks | Result |
|---|---|---|---|
| Pipeline | `test_t1_truck_parsed` | A truck description gives type truck, color blue, make Ford F150 | Passed |
| Pipeline | `test_t2_log_line_format` | Log line for the 12:00 Garage frame has the exact expected text | Passed |
| Pipeline | `test_t12_bad_data` | Invalid entries (missing time, bad time, empty description) are skipped with a warning, valid rows kept | Passed |
| Pipeline | `test_t13_empty_json` | An empty list returns `[]` without a crash | Passed |
| Pipeline | `test_duplicate_frame_ids_dropped` | Duplicate frame IDs are dropped | Passed |
| Pipeline | `test_frames_sorted_by_time` | Frames come back in time order | Passed |
| Alerts | `test_t3_person_loitering_main_gate` | Person at Main Gate at night raises a HIGH alert | Passed |
| Alerts | `test_t4_person_at_main_gate_day` | Same scene at midday raises none | Passed |
| Alerts | `test_t5_gate_open_alert_message` | Open gate at night raises the gate-open alert | Passed |
| Alerts | `test_t6_person_loitering_restricted` | Loitering at a restricted location | Passed |
| Alerts | `test_t7_gate_closed_no_alert` | A closed gate raises nothing | Passed |
| Alerts | `test_t14_runtime_alert` | A frame passed in at runtime is alerted immediately | Passed |
| Alerts | `test_t15_dedupe_multiple_rules` | Several HIGH situations at different rules are all raised, none lost | Passed |
| Alerts | `test_t16_night_boundary` | Boundary times around 21:00 and 05:00 (start inclusive, end exclusive) | Passed |
| Alerts | `test_dedupe_regression` | Same rule is muted at 00:06 and 00:11 and fires again later | Passed |
| Alerts | `test_r_b_loitering_restricted` | 3 person frames within 15 minutes at a restricted location | Passed |
| Alerts | `test_r_f_returning_intruder` | Returning-person rule fires | Passed |
| Alerts | `test_one_alert_per_frame_highest_severity` | Only the highest severity is returned per frame | Passed |
| Alerts | `test_frame_no_objects_returns_none` | A frame with no objects raises nothing | Passed |
| Alerts | `test_r_e_repeat_vehicle` | Second sighting of a vehicle raises a LOW repeat-visitor alert | Passed |
| Alerts | `test_unidentified_vehicles_do_not_trigger_repeat_visitor` | Two trucks with no color or make are not incorrectly identified as the same vehicle | Passed |
| Alerts (mine) | `test_loitering_at_warehouse_fires_but_not_at_garage` | 3 person frames within 15 minutes at the Warehouse raise R-B, but the same at the Garage (not a restricted location) does not. Written by me, not generated | Passed |
| Returning person | `test_rf_fires_for_two_visits_in_the_same_night` | 21:30 and 23:00 raise one HIGH alert | Passed |
| Returning person | `test_rf_fires_for_visits_on_both_sides_of_midnight` | 00:01 and 21:00 count as two visits (design choice) | Passed |
| Returning person | `test_rf_does_not_fire_for_a_single_night_visit` | One visit is not a return | Passed |
| Returning person | `test_rf_ignores_daytime_visits` | Daytime visits do not count | Passed |
| Returning person | `test_rf_does_not_pair_a_gate_visit_with_a_garage_visit` | Visits at other locations do not pair | Passed |
| Database | `test_t8_truck_stored_and_found_by_object` | A truck frame is stored and found by object | Passed |
| Database | `test_t9_time_range_start_inclusive_end_exclusive` | 00:01 is in `by_time("00:00","01:00")`, 01:00 is out | Passed |
| Database | `test_t10_location_and_object_queries_case_insensitive` | Location and object queries ignore case | Passed |
| Database | `test_t13_empty_database_queries_return_empty` | Every query on an empty database returns empty | Passed |
| Database | `test_t14_frame_added_at_runtime_is_queryable_immediately` | A new frame is queryable at once | Passed |
| Database | `test_by_object_unknown_type_returns_empty` | `by_object("helicopter")` returns `[]` | Passed |
| Database | `test_same_type_objects_in_one_frame_keep_both_rows` | Two cars in one frame keep both rows, re-adding keeps the count | Passed |
| Database | `test_old_objects_schema_is_migrated` | An old-schema table is upgraded automatically | Passed |
| Database | `test_add_alert_is_idempotent_on_frame_and_rule` | Adding the same alert twice leaves one row | Passed |
| Database | `test_alert_filter_by_severity` | Severity filter returns only that severity | Passed |
| Database | `test_readding_frame_replaces_its_objects` | Re-adding a frame replaces its objects | Passed |
| Database | `test_pending_index_count` | Pending count drops after marking indexed | Passed |
| Agent and tools | `test_tool_search_by_object_truck_lines` | Truck search shows 12:00 and 17:30 | Passed |
| Agent and tools | `test_tool_search_by_time_range` | Time search starts at 00:01, 00:06, 00:11 and stays in range | Passed |
| Agent and tools | `test_tool_search_by_time_wraps_midnight` | Time search from 21:00 to 05:00 includes both sides of midnight and excludes times outside the range | Passed |
| Agent and tools | `test_tool_get_alerts_high_only` | HIGH filter returns only HIGH lines | Passed |
| Agent and tools | `test_tools_return_no_records_message_for_unknown_input` | Unknown input gives "No matching records." | Passed |
| Agent and tools | `test_t18_summarize_day_is_one_sentence` | Summary is exactly one sentence | Passed |
| Agent and tools | `test_summary_names_the_high_alerts_in_one_sentence` | Summary is one sentence, ends with a period, and mentions the HIGH alert count and Main Gate | Passed |
| Agent and tools | `test_t17_vehicle_question_gives_llm_the_vehicle_records` | The LLM receives truck, van and car records for a vehicle question | Passed |
| Agent and tools | `test_agent_passes_tool_arguments_to_the_tool` | Tool arguments chosen by the LLM reach the tool | Passed |
| Agent and tools | `test_five_follow_up_questions_carry_earlier_turns` | On question 5 the LLM context contains question 1 | Passed |
| Agent and tools | `test_agent_falls_back_to_offline_when_llm_fails` | A failing LLM falls back to offline mode, no crash | Passed |
| Agent and tools | `test_keyword_router_always_ends_with_recommendation` (5 cases) | Offline answers end with a recommendation | Passed |
| Agent and tools | `test_agent_offline_prefix_and_context` | Offline answers are prefixed and stored as turns | Passed |
| Agent and tools | `test_agent_reset_clears_context` | Reset clears all memory | Passed |
| Context | `test_context_memory_vehicle_counts_and_alerts` | F150 is named separately (12:00, 17:30), HIGH alerts listed first, rebuild does not duplicate | Passed |
| Context | `test_context_memory_long_chat_stays_small` | After 12 turns the text is at most 1500 characters, older turns are summarized | Passed |
| Live | `test_live_agent_answers_with_groq` | Real Groq agent mentions the truck (only runs with `RUN_LIVE_TESTS=1`) | Skipped |
| Semantic (slow) | `test_t11_suspicious_person_surfaces_the_gate_loitering_event` | "suspicious person" ranks a night frame first and puts 2 or more Main Gate loitering frames in the top 5 | Passed |
| Semantic (slow) | `test_sample_index_has_every_frame` | One index entry per valid frame | Passed |
| Semantic (slow) | `test_indexing_same_frames_twice_keeps_count` | Re-indexing does not duplicate | Passed |
| Semantic (slow) | `test_t13_empty_index_returns_empty_list` | Empty index returns `[]` | Passed |
| Semantic (slow) | `test_empty_and_blank_query_return_empty_list` | Blank queries return `[]` | Passed |
| Semantic (slow) | `test_t14_frame_added_at_runtime_is_searchable` | A new frame is found by the next query | Passed |
| Scale (slow) | `test_t19_scale_5000_frames` | 5,000 frames ingest and query within limits | Passed |
| Scale (slow) | `test_t19_semantic_500_frames_under_60_seconds` | 500 frames index and one query within limit | Passed |
 
## 5. Dynamic inputs and emergency responses
 
Frames can arrive one at a time, so several tests feed the engine and the databases at runtime instead of loading a whole file. `test_t14_runtime_alert` passes a new frame to `AlertEngine.process` and checks it is alerted immediately. The database and semantic tests check that a frame added at runtime is queryable and searchable straight away.
 
For emergencies, `test_t15_dedupe_multiple_rules` builds several HIGH situations (person at the gate, gate open, a returning person) and checks that all are raised, in time order, and none is hidden by the dedupe window. The dedupe regression test shows that the same rule at the same place is muted for 10 minutes but fires again afterwards. If the LLM fails, the agent falls back to the offline keyword router, which is tested in `test_agent_falls_back_to_offline_when_llm_fails`.
 
## 6. Scale results
 
Measured on the development laptop (Windows, Python 3.13):
 
| Test | Frames | Result |
|---|---|---|
| T19 (pipeline, alert engine, SQLite) | 5,000 | ingestion 0.70 s, 540 alerts raised, `by_time` query 2.1 ms, `by_object` query 11.9 ms |
| T19B (embedding and ChromaDB) | 500 | indexing 27.93 s, one semantic query 38.7 ms |
 
Semantic indexing is by far the slowest step because each frame is embedded one at a time. Batching the embeddings is the obvious speed-up.
 
## 7. Issues found during validation
 
| Issue | How it was found | Fix and regression test |
|---|---|---|
| Dedupe boundary: the check used `<`, so a rule at exactly 10 minutes re-alerted (00:11) | Reading the alert list for 00:00 to 01:00 | Changed to `<=`. Covered by `test_dedupe_regression` |
| Objects table key `(frame_id, type)` collapsed two objects of the same type in a frame, then crashed on insert | The first 5,000-frame scale test raised `IntegrityError` | Key is now `(frame_id, obj_index)`. Covered by `test_same_type_objects_in_one_frame_keep_both_rows` and `test_old_objects_schema_is_migrated` |
| Stale alert left in `data/drone.db` after a rule change | The context output listed an alert that `main.py` no longer printed | `main.py` clears alerts and objects at the start of each run |
| Returning-person rule paired visits from different nights, then was redesigned | Checking time logic around midnight | R-F now counts night-hour visits per day by design. Covered by the five `test_rf_...` tests |
| Semantic search ranked the 00:01 "standing" frame below the "pacing" frames | The first version of T11 failed | Test now checks that the loitering event is surfaced and a night frame ranks first. Kept as a documented finding |
| Windows file locking made temporary ChromaDB folders fail to delete | A failing semantic test | Tests use pytest's `tmp_path` and release the index before cleanup |
 
### Checking that the tests can fail
 
To check that the tests are sensitive, I changed `night_start` in `src/alerts.py` from 21:00 to 22:00 and re-ran the suite. `test_t16_night_boundary` failed, as expected, because the 21:00 boundary frame no longer counted as night. I restored the file with `git checkout src/alerts.py` and the suite passed again. This shows the boundary test depends on the configured night hours and does not pass by accident.
 
## 8. Limitations
 
- The LLM is mocked, so the wording of real answers is not validated.
- The semantic tests depend on the `all-MiniLM-L6-v2` embedding model, and the T11 ranking could change with another model.
- Repeat-vehicle identity uses color and make, and falls back to type when those are missing.
- Night hours are simulated and configurable.
- R-F counts night-hour visits across one day. Multi-day data would need real dates.
- Timing numbers depend on the machine.
 