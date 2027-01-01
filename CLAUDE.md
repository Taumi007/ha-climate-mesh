# ClimateMesh – notes for contributors and agents

- Custom Home Assistant integration, domain `climate_mesh`, installed via HACS.
- `custom_components/climate_mesh/core/` is pure Python (no Home Assistant
  imports) so models can be unit tested and simulated. Keep it that way.
- One hub config entry (house-wide options) plus one `room` subentry per room.
  Entities are added with `config_subentry_id`.
- Every decision must carry a human-readable reason (entity attribute).
- A room in shadow mode (the default) never calls a device service; only the
  ventilation reminder, the "measurement done" message and the weekly/monthly
  heating report (a notification the user configured, plus a Home Assistant
  notification) are sent in any mode,
  and the hub reads the hourly forecast (`weather.get_forecasts`, read only)
  (`tests/test_integration.py::test_no_service_calls_in_shadow_mode`). The
  heating-controller automatics (curve step, comfort shift, summer preset,
  sun-ahead setback, flow after the split's help, base setpoints) call the
  controller only when their opt-in options are on (default off); so does
  the buffer tank's PV-surplus setpoint (`buffer.pv_charge_auto`) and the
  pressure balance's ventilation-unit setpoint and preset (`balance.active`
  in the airflow store, `airflow_store.py`); fans it starts, and those of a
  room's pressure target, switch only in rooms in active mode. Device
  plans are pure functions in `core/actuation.py`; `control.py` executes them
  only for rooms in active mode.
- Code, comments and commit messages in English; UI strings in `strings.json`,
  `translations/en.json` and `translations/de.json` (keep all three in sync).
- The sidebar panel lives in `custom_components/climate_mesh/frontend/`: plain
  ES modules, no build step, styled only with HA theme variables like
  ha-power-tree. It reads structure from the `climate_mesh/get` websocket
  command and live values from entity states; it must stay usable in the HA
  iPhone app (bottom sheet, 44 px touch targets). Check with
  `node --input-type=module --check < file.js` (plain `node --check` misses
  syntax errors in these modules). UI harness: `tests/ui/` (see HANDOFF).
- Tests: `pip install -r requirements_test.txt ruff`, then `ruff check .`,
  `ruff format --check .` and `pytest`.
- Handover notes for a fresh session (state, release steps, open questions):
  `docs/HANDOFF.md`.
