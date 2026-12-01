"""舊路徑：鯨躍登入已移到 tools/common/site_login/cetustek.py（2026-12-02），這裡只轉接。"""
from tools.common.site_login.cetustek import (  # noqa: F401
    KEEP_LOGIN_ENV,
    ensure_expected_ei_login,
    logout_quietly,
    open_ei_page,
    prepare_download_session,
)
