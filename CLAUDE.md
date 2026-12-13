# ClimateMesh – notes for contributors and agents

- Custom Home Assistant integration, domain `climate_mesh`, installed via HACS.
- `custom_components/climate_mesh/core/` is pure Python (no Home Assistant
  imports) so models can be unit tested and simulated. Keep it that way.
- One hub config entry (house-wide options) plus one `room` subentry per room.
  Entities are added with `config_subentry_id`.
- Every decision must carry a human-readable reason (entity attribute).
- A room in shadow mode (the default) never calls a device service; only the
  ventilation reminder (a notification the user configured) is sent in any mode
  (`tests/test_integration.py::test_no_service_calls_in_shadow_mode`). Device
  plans are pure functions in `core/actuation.py`; `control.py` executes them
  only for rooms in active mode.
- Code, comments and commit messages in English; UI strings in `strings.json`,
  `translations/en.json` and `translations/de.json` (keep all three in sync).
- Tests: `pip install -r requirements_test.txt ruff`, then `ruff check .`,
  `ruff format --check .` and `pytest`.
