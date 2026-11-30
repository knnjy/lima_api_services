from app.LivestockRegistry.dto.animal_group_detail_response import EventType


# Positive events increase stock; negative events decrease it.
EVENT_TYPE_DIRECTIONS: dict[EventType, int] = {
    "initial": 1,
    "born": 1,
    "purchased": 1,
    "sold": -1,
    "died": -1,
    "harvested": -1,
    "culled": -1,
    "lost": -1,
    "correction_increase": 1,
    "correction_decrease": -1,
}
