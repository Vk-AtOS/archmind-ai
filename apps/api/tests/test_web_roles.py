"""ARCH-196: the web app hides controls by role using its own copy of the API's permission table."""

import re
from pathlib import Path

from archmind.security import CAN

ROLES_TS = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "roles.ts"


def test_web_roles_mirror_the_api_permission_table() -> None:
    block = re.search(r"export const CAN = \{(.*?)\} as const", ROLES_TS.read_text(), re.S)
    assert block, "CAN table not found in roles.ts"
    web = {
        name: set(re.findall(r'"(\w+)"', roles))
        for name, roles in re.findall(r"(\w+): \[(.*?)\]", block.group(1))
    }
    assert web == CAN
