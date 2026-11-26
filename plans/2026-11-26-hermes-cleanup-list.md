# Thư mục `hermes/`: cái gì còn dùng (26/11/2026)

> **Đã duyệt (anh Phúc, 26/11/2026):** giữ `sync_backup.py`, xóa các dòng "Xóa được" và `restore.py`.

Hermes đã gỡ khỏi máy: không còn `~/.hermes`, không có tác vụ định kỳ nào tên Hermes, lệnh `hermes` không có trên PATH.

| File | Đang dùng bởi | Đề xuất |
|---|---|---|
| `qa_browser.py`, `cdp_qa.py` | `agents/ui-qa.md`, skill `ui-qa-browser-use` | **Giữ.** Muốn chuyển sang `tools/qa/` thì sửa cả tác vụ định kỳ `Forge QA browser update` (chạy `hermes\qa_browser.py`) |
| `hindsight/` (config, daemon.env, watchdog) | Tác vụ `HindsightWatchdog`, daemon cổng 9177 | **Giữ** |
| `hindsight_setup.py` | Skill `memory-governance`, tài liệu tái lập (`import` bank) | **Giữ** (`watchdog.ps1` không gọi file này) |
| `plugins/forge-permissions/guard.py` | Vỏ trỏ tới `tools/guard/guard.py` (một đợt) | Xóa cùng plugin |
| `plugins/forge-permissions/__init__.py`, `plugin.yaml` | Chỉ Hermes; `tests/test_forge_permissions_plugin.py` | Xóa được; phần test của `guard.py` giữ lại, chỉ bỏ phần test plugin |
| `sync_to_hermes.py` | Hermes; `restore.py` gọi; hai test trong `tests/test_forge_permissions_plugin.py` | Xóa được nếu `restore.py` cũng đi |
| `adapter-forge.md`, `adapter-subagent.md`, `overrides/` | Chỉ `sync_to_hermes.py`; test contract đọc | Xóa được cùng các dòng test |
| `mcp-servers.json` | `sync_to_hermes.py`, `restore.py`, `sync_backup.py` | Xóa được nếu ba file đó cũng đi |
| `sync_backup.py` | Backup bank Hindsight sang repo `hermes-state`; `REINSTALL-SETUP.md` nhắc; một test | **Cần anh quyết:** đang được ghi là đường backup của bank |
| `restore.py` | `REINSTALL-SETUP.md` nhắc, nhưng script dừng ngay khi không có lệnh `hermes`, nên hiện không chạy được; import bank dùng `hindsight_setup.py` | **Cần anh quyết**, đi cùng `sync_backup.py` |

Nếu xóa hết dòng "Xóa được": giảm khoảng 46 KB mã và prompt cũ. Nên làm thành một ticket riêng, có `sentinel`, sau khi anh duyệt.
