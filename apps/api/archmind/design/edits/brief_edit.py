"""change_brief: the new DesignBrief an operation asks for (ARCH-200). Regeneration is done by the caller
with the same code the brief route uses (archmind/briefs.py)."""

from pydantic import ValidationError

from archmind.design.brief import DesignBrief, RoomRequest
from archmind.design.edits.ops import ChangeBrief, EditRefused, mm_to_m


def changed_brief(brief: DesignBrief, op: ChangeBrief) -> DesignBrief:
    data = brief.model_dump()
    rooms: list[dict[str, object]] = data["rooms"]
    if op.bedrooms is not None:
        beds = [r for r in rooms if r["type"] == "bedroom"]
        if beds:
            beds[0]["count"] = op.bedrooms
            for extra in beds[1:]:
                rooms.remove(extra)
        else:
            rooms.append(RoomRequest(type="bedroom", count=op.bedrooms).model_dump())
    if op.dining is not None:
        has = any(r["type"] == "dining" for r in rooms)
        if op.dining and not has:
            rooms.append(RoomRequest(type="dining").model_dump())
        elif not op.dining:
            data["rooms"] = rooms = [r for r in rooms if r["type"] != "dining"]
    if op.floors is not None:
        data["floors"] = op.floors
    if op.setbacks_mm is not None:
        for side, mm in op.setbacks_mm.model_dump().items():
            if mm is not None:
                data["setbacks"][side] = mm_to_m(mm)
    if op.plot_width_mm is not None:
        data["plot_width_m"] = mm_to_m(op.plot_width_mm)
    if op.plot_depth_mm is not None:
        data["plot_depth_m"] = mm_to_m(op.plot_depth_mm)
    for area in op.room_areas:
        wanted = [r for r in rooms if r["type"] == area.room_type]
        if not wanted:
            raise EditRefused("invalid_brief", f"The brief has no {area.room_type} room to give a size to.")
        for r in wanted:
            r["target_area_m2"] = area.target_area_m2
    try:
        new = DesignBrief.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(str(err["msg"]).removeprefix("Value error, ") for err in e.errors())
        raise EditRefused("invalid_brief", f"The changed brief is not valid: {problems}.") from e
    if new == brief:
        raise EditRefused("no_change", "Those values are already in the brief.")
    return new
