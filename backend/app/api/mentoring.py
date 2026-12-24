import uuid
from typing import Literal

from fastapi import APIRouter

from app.api.deps import AppSettings, Change, CurrentActor, DbSession
from app.models.enums import CallStatus
from app.schemas.common import Envelope, Saved, ok
from app.schemas.joiner import AnswerIn, MentoringOut, SlotIn
from app.services import buddy

router = APIRouter(prefix="/mentoring", tags=["my buddies"])

RESPONSES = {
    "confirm": CallStatus.CONFIRMED,
    "decline": CallStatus.DECLINED,
    "reschedule": CallStatus.RESCHEDULED,
}


@router.get("")
def get_mentoring(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[MentoringOut]:
    return ok(buddy.mentoring(session, actor, settings.today()))


@router.post("/questions/{question_id}/answer")
def answer(question_id: uuid.UUID, body: AnswerIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: buddy.answer(change.session, change.actor, question_id, body.answer)
        )
    )


@router.post("/calls/{call_id}/{response}")
def respond(
    call_id: uuid.UUID, response: Literal["confirm", "decline", "reschedule"], change: Change
) -> Envelope[Saved]:
    status = RESPONSES[response]
    return ok(
        change.run(
            None, lambda: buddy.respond_to_call(change.session, change.actor, call_id, status)
        )
    )


@router.post("/slots")
def add_slot(body: SlotIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: buddy.add_slot(change.session, change.actor, body)))


@router.delete("/slots/{slot_id}")
def remove_slot(slot_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(change.run(None, lambda: buddy.remove_slot(change.session, change.actor, slot_id)))
