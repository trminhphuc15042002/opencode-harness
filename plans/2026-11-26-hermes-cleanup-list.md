# Thư mục `hermes/`: cái gì còn dùng (26/11/2026)

> Chỉ là danh sách. **Chưa xóa gì**; cần anh Phúc duyệt từng dòng.

Hermes đã gỡ khỏi máy: không còn `~/.hermes`, không có tác vụ định kỳ nào tên Hermes.

| File | Đang dùng bởi | Đề xuất |
|---|---|---|
| `qa_browser.py`, `cdp_qa.py` | `agents/ui-qa.md`, skill `ui-qa-browser-use` | **Giữ.** Có thể chuyển sang `tools/qa/` sau |
| `hindsight/` (config, daemon.env, watchdog) | Tác vụ `HindsightWatchdog`, daemon cổng 9177 | **Giữ** |
| `hindsight_setup.py` | `hindsight/watchdog.ps1`, tài liệu tái lập | **Giữ** |
| `plugins/forge-permissions/guard.py` | Vỏ trỏ tới `tools/guard/guard.py` (một đợt) | Xóa cùng plugin |
| `plugins/forge-permissions/__init__.py`, `plugin.yaml` | Chỉ Hermes; `tests/test_forge_permissions_plugin.py` | Xóa được; phần test của `guard.py` giữ lại, chỉ bỏ phần test plugin |
| `sync_to_hermes.py` | Chỉ Hermes; `tests/test_forge_runtime_contract.py` nhắc tới | Xóa được |
| `adapter-forge.md`, `adapter-subagent.md`, `overrides/` | Chỉ `sync_to_hermes.py`; test contract đọc | Xóa được cùng các dòng test |
| `mcp-servers.json` | Chỉ `sync_to_hermes.py` | Xóa được |
| `sync_backup.py` | Backup bank Hindsight sang repo `hermes-state`; `REINSTALL-SETUP.md` nhắc | **Cần anh quyết:** còn là đường backup duy nhất của bank |
| `restore.py` | Bước cài lại máy: import bank Hindsight | **Cần anh quyết**, đi cùng `sync_backup.py` |

Nếu xóa hết dòng "Xóa được": giảm khoảng 46 KB mã và prompt cũ. Nên làm thành một ticket riêng, có `sentinel`, sau khi anh duyệt.
