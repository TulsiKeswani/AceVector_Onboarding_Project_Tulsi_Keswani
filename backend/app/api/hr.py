import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response

from app.ai import escalation_writer
from app.ai.daily_brief import BriefCache, BriefFacts, brief_by_rules, gather_brief, write_brief
from app.ai.hr_assistant import HrFacts, answer_hr_question, gather
from app.api import template_routes
from app.api.assistant import AiOff, Providers, count_ai_use
from app.api.deps import AppSettings, Change, CurrentActor, DbSession, Limit, Offset
from app.api.sharing import AppStorage
from app.core.access import Actor
from app.core.errors import ForbiddenError, RateLimitedError
from app.core.rate_limit import check_rate
from app.email.client import Mailer
from app.models import OnboardingAssignment
from app.models.enums import (
    DelayCause,
    EscalationKind,
    EscalationStatus,
    HrCallStatus,
    InviteStatus,
    Phase,
    ReadinessBand,
    TaskParty,
    UserRole,
)
from app.schemas.assistant import QuestionIn
from app.schemas.common import Envelope, Saved, ok, page
from app.schemas.feedback import FeedbackInsightsOut
from app.schemas.home_layout import HomeLayout, HomeLayoutOut
from app.schemas.hr import (
    BriefOut,
    ConfidentialAnswerOut,
    EscalationDraftOut,
    EscalationIn,
    EscalationOut,
    HandOverIn,
    HomeOut,
    HrAnswerOut,
    HrCallIn,
    HrJoinerDetailOut,
    HrJoinerOut,
    InviteEmailOut,
    InviteOut,
    MessageCardOut,
    MessageIn,
    MessagesDismissIn,
    MessagesSendIn,
    NewJoinerIn,
    NewTemplateIn,
    NoteIn,
    OptionsOut,
    OverviewOut,
    OwnersIn,
    PhotoIn,
    PlanWriterOut,
    PrivateMessageOut,
    RemovalIn,
    RemovedJoinerOut,
    ResolutionIn,
    SentMessageOut,
    Stage,
    SwitchTemplateIn,
    TemplateRoleIn,
    TodayOut,
    WorkItemOut,
)
from app.schemas.manager import ReviewOut
from app.services import (
    escalations,
    feedback,
    home_layout,
    hr_calls,
    hr_messages,
    invites,
    meetings,
    organisation,
    people_ops,
    photos,
    removal,
    reviews,
    samples,
    support,
    template_drafts,
    today,
)
from app.services.kept_pages import KeptPages
from app.services.plan_writers import suggest_writers
from app.services.readiness import refresh_readiness
from app.services.team import refresh_alerts

EMAILS_PER_HOUR, EMAILS_PER_JOINER = 30, 5


def get_mailer(settings: AppSettings) -> Iterator[Mailer]:
    with httpx.Client(timeout=settings.email_timeout_seconds) as http:
        yield Mailer(http, settings)


AppMailer = Annotated[Mailer, Depends(get_mailer)]


def _count_email(actor: Actor, assignment_id: uuid.UUID) -> None:
    hour = timedelta(hours=1)
    check_rate("invite-email-joiner", str(assignment_id), EMAILS_PER_JOINER, hour)
    # Visitors on the sample account share it, so they must not use up the real HR person's emails.
    kind = "invite-email-sender" if actor.with_password else "invite-email-sample"
    check_rate(kind, str(actor.id), EMAILS_PER_HOUR, hour)


def require_hr(actor: CurrentActor) -> None:
    if actor.role != UserRole.HR:
        raise ForbiddenError("This page is for the HR team.")


router = APIRouter(prefix="/hr", tags=["hr"], dependencies=[Depends(require_hr)])


def _joiners(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> list[OnboardingAssignment]:
    """Every active joiner, with their alerts brought up to date."""
    found = organisation.everyone(session, actor)
    changed = refresh_alerts(session, found, settings)
    if escalations.sync(session, found, settings) or changed:
        found = organisation.everyone(session, actor)
    return list(found)


Joiners = Annotated[list[OnboardingAssignment], Depends(_joiners)]


def _kept_pages(request: Request, settings: AppSettings) -> KeptPages:
    if not hasattr(request.app.state, "kept_pages"):
        # Tests change the database directly, which nothing here could notice.
        request.app.state.kept_pages = KeptPages(on=settings.app_env != "test")
    pages: KeptPages = request.app.state.kept_pages
    return pages


class HrPages:
    """HR's pages about everyone. Each is worked out again only when something has changed."""

    def __init__(
        self,
        pages: Annotated[KeptPages, Depends(_kept_pages)],
        session: DbSession,
        actor: CurrentActor,
        settings: AppSettings,
    ) -> None:
        self._pages, self._session = pages, session
        self._actor, self._settings = actor, settings

    def get[T](self, name: str, build: Callable[[list[OnboardingAssignment]], T]) -> T:
        def work_out() -> tuple[T, int]:
            joiners = self._up_to_date()
            return build(joiners), len(joiners)

        return self._pages.get(name, self._session, self._actor, self._settings, work_out)

    def bring_up_to_date(self) -> None:
        """Alerts and drafts are written when something has changed since the last look."""
        self._up_to_date(load=False)

    def _up_to_date(self, *, load: bool = True) -> list[OnboardingAssignment]:
        loaded: list[OnboardingAssignment] | None = None

        def check() -> tuple[None, int]:
            nonlocal loaded
            loaded = _joiners(self._session, self._actor, self._settings)
            return None, len(loaded)

        self._pages.get("up to date", self._session, self._actor, self._settings, check)
        if loaded is None and load:
            loaded = list(organisation.everyone(self._session, self._actor))
        return loaded or []


Pages = Annotated[HrPages, Depends()]


@router.get("/overview")
def overview(session: DbSession, pages: Pages, settings: AppSettings) -> Envelope[OverviewOut]:
    def build(joiners: list[OnboardingAssignment]) -> OverviewOut:
        pending, pulse = escalations.count_open(session, joiners)
        return organisation.overview(session, joiners, settings, pending, pulse)

    return ok(pages.get("overview", build))


@router.get("/feedback-insights")
def feedback_insights(
    session: DbSession, pages: Pages, settings: AppSettings
) -> Envelope[FeedbackInsightsOut]:
    return ok(pages.get("feedback", lambda joiners: feedback.for_hr(session, joiners, settings)))


@router.get("/joiners")
def joiners(
    session: DbSession,
    pages: Pages,
    settings: AppSettings,
    search: Annotated[str | None, Query(max_length=100)] = None,
    department: Annotated[str | None, Query(max_length=100)] = None,
    phase: Phase | None = None,
    band: ReadinessBand | None = None,
    role: Annotated[str | None, Query(max_length=120)] = None,
    stage: Stage | None = None,
    overdue: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[HrJoinerOut]]:
    rows = pages.get("joiners", lambda all_: organisation.joiner_rows(session, all_, settings))
    chosen = organisation.filter_rows(rows, search, department, phase, band, role, stage, overdue)
    return ok(*page(chosen, limit, offset))


@router.post("/joiners")
def add_joiner(
    body: NewJoinerIn, change: Change, settings: AppSettings, mailer: AppMailer
) -> Envelope[Saved]:
    """Saves the joiner and their whole plan first, so a problem with email never loses them."""
    session, actor = change.session, change.actor
    saved = change.run(body, lambda: people_ops.add_joiner(session, actor, body, settings.today()))
    if not body.send_invite:
        return ok(saved)
    joiner = organisation.one_joiner(session, actor, saved.id)
    status = joiner.employee.invite_status
    # A repeat of the same request finds the status already set, so it never sends twice.
    if status == InviteStatus.NOT_SENT:
        try:
            _count_email(actor, saved.id)
            status = invites.email_link(session, actor, saved.id, mailer, settings).status
        except RateLimitedError:
            status = InviteStatus.NOT_SENT
    return ok(Saved(id=saved.id, status=f"invite_{status.value}"))


@router.get("/reviews")
def list_reviews(
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    department: Annotated[str | None, Query(max_length=100)] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[ReviewOut]]:
    """What managers wrote after 90 days. HR reads it here and cannot change it."""
    return ok(*reviews.for_hr(session, actor, settings, department, limit, offset))


@router.get("/joiners/removed")
def removed_joiners(
    session: DbSession, limit: Limit = 20, offset: Offset = 0
) -> Envelope[list[RemovedJoinerOut]]:
    return ok(*removal.list_removed(session, limit, offset))


@router.post("/joiners/{assignment_id}/remove")
def remove_joiner(assignment_id: uuid.UUID, body: RemovalIn, change: Change) -> Envelope[Saved]:
    """Stops their access and closes what is open. Nothing is deleted."""
    return ok(
        change.run(
            body,
            lambda: removal.remove(change.session, change.actor, assignment_id, body.reason),
        )
    )


@router.post("/joiners/{assignment_id}/restore")
def restore_joiner(assignment_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: removal.restore(change.session, change.actor, assignment_id))
    )


@router.get("/joiners/{assignment_id}")
def joiner(
    assignment_id: uuid.UUID, session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[HrJoinerDetailOut]:
    assignment = organisation.one_joiner(session, actor, assignment_id)
    if escalations.sync(session, [assignment], settings):
        assignment = organisation.one_joiner(session, actor, assignment_id)
    found = escalations.for_joiner(session, assignment)
    cards = hr_messages.cards(session, [assignment])
    write_to = escalations.recipients(assignment, settings.today())
    late = escalations.late_table(session, assignment, settings.today())
    return ok(
        organisation.joiner_detail(
            session, actor, assignment, settings, found, cards, write_to, late
        )
    )


@router.post("/joiners/{assignment_id}/invite")
def invite(
    assignment_id: uuid.UUID, session: DbSession, actor: CurrentActor
) -> Envelope[InviteOut]:
    """Makes a sign-up link. Safe to repeat: a new link replaces the last one.

    It has no Idempotency-Key, because the stored reply would then contain the secret link.
    """
    return ok(invites.create_link(session, actor, assignment_id))


@router.post("/joiners/{assignment_id}/invite-email")
def email_invite(
    assignment_id: uuid.UUID,
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    mailer: AppMailer,
) -> Envelope[InviteEmailOut]:
    """Emails a new link to set a password. The earlier link stops working."""
    organisation.one_joiner(session, actor, assignment_id)
    _count_email(actor, assignment_id)
    return ok(invites.email_link(session, actor, assignment_id, mailer, settings))


@router.post("/joiners/{assignment_id}/photo")
def add_photo(assignment_id: uuid.UUID, body: PhotoIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: photos.set_photo(change.session, change.actor, assignment_id, body.image),
        )
    )


@router.delete("/joiners/{assignment_id}/photo")
def remove_photo(assignment_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: photos.remove_photo(change.session, change.actor, assignment_id))
    )


@router.get("/photos/{photo_id}")
def photo(photo_id: uuid.UUID, session: DbSession) -> Response:
    """Only for HR, like everything here."""
    found = photos.get_photo(session, photo_id)
    return Response(found.content, media_type=found.kind)


@router.post("/joiners/{assignment_id}/owners")
def reassign(
    assignment_id: uuid.UUID, body: OwnersIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    def apply() -> Saved:
        saved = people_ops.reassign(change.session, change.actor, assignment_id, body)
        # Buddy steps may stop waiting on the manager, which can change the signals.
        joiner = organisation.one_joiner(change.session, change.actor, assignment_id)
        refresh_readiness(change.session, joiner, settings)
        return saved

    return ok(change.run(body, apply))


@router.post("/joiners/{assignment_id}/template")
def switch_template(
    assignment_id: uuid.UUID, body: SwitchTemplateIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    def apply() -> Saved:
        saved = people_ops.switch_template(
            change.session, change.actor, assignment_id, body, settings.today()
        )
        joiner = organisation.one_joiner(change.session, change.actor, assignment_id)
        refresh_readiness(change.session, joiner, settings)
        return saved

    return ok(change.run(body, apply))


@router.post("/joiners/{assignment_id}/check-ins/{survey_id}/open")
def open_confidential_check_in(
    assignment_id: uuid.UUID, survey_id: uuid.UUID, session: DbSession, actor: CurrentActor
) -> Envelope[ConfidentialAnswerOut]:
    """Shows a confidential answer and records who opened it.

    It has no Idempotency-Key, because the stored reply would then contain the answer.
    """
    return ok(escalations.open_confidential(session, actor, assignment_id, survey_id))


@router.post("/joiners/{assignment_id}/escalation-draft")
def draft_escalation(
    assignment_id: uuid.UUID,
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    providers: Providers,
    send_to: TaskParty = TaskParty.MANAGER,
) -> Envelope[EscalationDraftOut]:
    """Only a suggestion: nothing is saved or sent."""
    count_ai_use(actor)
    assignment = organisation.one_joiner(session, actor, assignment_id)
    known = escalation_writer.gather(assignment, send_to, settings.today())
    session.close()  # Do not hold a database connection while waiting for the AI.
    return ok(escalation_writer.write(known, providers))


@router.post("/joiners/{assignment_id}/escalations")
def raise_escalation(
    assignment_id: uuid.UUID, body: EscalationIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: escalations.raise_item(
                change.session, change.actor, assignment_id, body, settings.today()
            ),
        )
    )


@router.post("/joiners/{assignment_id}/calls")
def plan_call(
    assignment_id: uuid.UUID, body: HrCallIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: hr_calls.plan(change.session, change.actor, assignment_id, body, settings),
        )
    )


@router.post("/calls/{call_id}")
def change_call(
    call_id: uuid.UUID, body: HrCallIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: hr_calls.change(change.session, change.actor, call_id, body, settings)
        )
    )


@router.post("/calls/{call_id}/complete")
def complete_call(call_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    done = HrCallStatus.DONE
    return ok(change.run(None, lambda: hr_calls.close(change.session, change.actor, call_id, done)))


@router.post("/calls/{call_id}/cancel")
def cancel_call(call_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    off = HrCallStatus.CANCELLED
    return ok(change.run(None, lambda: hr_calls.close(change.session, change.actor, call_id, off)))


@router.get("/escalations")
def escalation_queue(
    session: DbSession,
    actor: CurrentActor,
    pages: Pages,
    status: EscalationStatus = EscalationStatus.PENDING,
    kind: EscalationKind | None = None,
    confidential: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[EscalationOut]]:
    pages.bring_up_to_date()
    found = escalations.list_queue(session, actor, status, kind, confidential, limit, offset)
    return ok(*found)


@router.post("/escalations/{item_id}/open")
def open_private_message(
    item_id: uuid.UUID, session: DbSession, actor: CurrentActor
) -> Envelope[PrivateMessageOut]:
    """Shows what a joiner wrote and records who opened it.

    It has no Idempotency-Key, because the stored reply would then contain the message.
    """
    return ok(escalations.open_message(session, actor, item_id))


@router.post("/escalations/{item_id}/message")
def edit_escalation(item_id: uuid.UUID, body: MessageIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: escalations.edit(change.session, change.actor, item_id, body.message)
        )
    )


@router.post("/escalations/{item_id}/approve")
def approve_escalation(item_id: uuid.UUID, body: MessageIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: escalations.approve(change.session, change.actor, item_id, body.message)
        )
    )


@router.post("/escalations/{item_id}/resolve")
def resolve_escalation(item_id: uuid.UUID, body: ResolutionIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: escalations.resolve(change.session, change.actor, item_id, body.note)
        )
    )


@router.post("/escalations/{item_id}/dismiss")
def dismiss_escalation(item_id: uuid.UUID, body: ResolutionIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: escalations.dismiss(change.session, change.actor, item_id, body.note)
        )
    )


router.include_router(template_routes.router)


@router.post("/templates")
def create_template(body: NewTemplateIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: template_drafts.create(change.session, change.actor, body)))


@router.post("/templates/{key}/role")
def change_template_role(key: str, body: TemplateRoleIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: template_drafts.change_role(change.session, change.actor, key, body)
        )
    )


@router.post("/templates/{key}/hand-over")
def hand_over_template(key: str, body: HandOverIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(body, lambda: template_drafts.hand_over(change.session, change.actor, key, body))
    )


@router.post("/templates/{key}/take-back")
def take_back_template(key: str, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: template_drafts.take_back(change.session, change.actor, key))
    )


@router.post("/templates/{key}/publish")
def publish_template(key: str, change: Change) -> Envelope[Saved]:
    return ok(change.run(None, lambda: template_drafts.publish(change.session, change.actor, key)))


@router.delete("/templates/{key}")
def discard_template(key: str, change: Change, storage: AppStorage) -> Envelope[Saved]:
    files: list[str] = []

    def apply() -> Saved:
        saved, keys = template_drafts.discard(change.session, change.actor, key)
        files.extend(keys)
        return saved

    saved = change.run(None, apply)
    for file in files:
        storage.delete(file)
    return ok(saved)


@router.get("/work")
def work(
    pages: Pages,
    settings: AppSettings,
    due: Literal["overdue", "soon"] | None = None,
    owner: TaskParty | None = None,
    department: Annotated[str | None, Query(max_length=100)] = None,
    cause: DelayCause | None = None,
    for_hr: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[WorkItemOut]]:
    everything = pages.get("work", lambda all_: organisation.work_items(all_, settings.today()))
    items = [
        i
        for i in everything
        if (due is None or i.is_overdue == (due == "overdue"))
        and owner in (None, i.owner)
        and department in (None, i.department)
        and cause in (None, i.cause)
        and for_hr in (None, i.for_hr)
    ]
    return ok(*page(items, limit, offset))


@router.get("/messages")
def messages(
    session: DbSession, pages: Pages, limit: Limit = 20, offset: Offset = 0
) -> Envelope[list[MessageCardOut]]:
    """What HR has to send, as one card for each person. Confidential items are not among them."""
    cards = pages.get("messages", lambda all_: hr_messages.cards(session, all_))
    return ok(*page(cards, limit, offset))


@router.post("/messages/send")
def send_messages(body: MessagesSendIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: hr_messages.send(change.session, change.actor, body)))


@router.post("/messages/dismiss")
def dismiss_messages(body: MessagesDismissIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: hr_messages.dismiss(change.session, change.actor, body)))


@router.get("/messages/sent")
def sent_messages(
    session: DbSession, actor: CurrentActor, limit: Limit = 20, offset: Offset = 0
) -> Envelope[list[SentMessageOut]]:
    return ok(*hr_messages.sent(session, actor, limit, offset))


@router.post("/notes")
def send_note(body: NoteIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: people_ops.send_note(change.session, change.actor, body)))


@router.get("/options")
def options(session: DbSession, settings: AppSettings) -> Envelope[OptionsOut]:
    choices = organisation.options(session)
    if settings.demo_sign_in:
        choices.sample = samples.sample_joiner(choices)
    return ok(choices)


@router.get("/plan-writers")
def plan_writers(
    session: DbSession,
    actor: CurrentActor,
    department_id: uuid.UUID,
    role: Annotated[str, Query(max_length=120)] = "",
    template: Annotated[str | None, Query(max_length=64)] = None,
) -> Envelope[list[PlanWriterOut]]:
    """Which manager to ask for a new role's plan, most suitable first."""
    return ok(suggest_writers(session, actor, department_id, role, template))


def _ai_facts(
    session: DbSession, actor: CurrentActor, joiners: Joiners, settings: AppSettings
) -> HrFacts:
    count_ai_use(actor)
    known = gather(
        organisation.overview(session, joiners, settings),
        organisation.joiner_rows(session, joiners, settings),
        joiners,
        settings.today(),
    )
    session.close()  # Do not hold a database connection while waiting for the AI.
    return known


AiFacts = Annotated[HrFacts, Depends(_ai_facts)]


@router.post("/support/{item_id}/complete")
def close_help_request(item_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: support.close_help_request(change.session, change.actor, item_id))
    )


@router.post("/ask")
def ask(body: QuestionIn, known: AiFacts, providers: Providers) -> Envelope[HrAnswerOut]:
    return ok(answer_hr_question(body.question, known, providers))


def _today(
    session: DbSession, actor: CurrentActor, pages: Pages, settings: AppSettings
) -> tuple[TodayOut, BriefFacts]:
    def build(joiners: list[OnboardingAssignment]) -> tuple[TodayOut, BriefFacts]:
        rows = organisation.joiner_rows(session, joiners, settings)
        queue = escalations.everything(session, actor)
        asked = support.help_requests(session, joiners)
        calls = meetings.planned_hr_calls(session, [a.id for a in joiners])
        found = today.build(joiners, rows, queue, asked, calls, settings)
        overview = organisation.overview(session, joiners, settings)
        return found, gather_brief(overview, joiners, found, queue)

    return pages.get("today", build)


Today = Annotated[tuple[TodayOut, BriefFacts], Depends(_today)]


def _brief_cache(request: Request) -> BriefCache:
    if not hasattr(request.app.state, "briefs"):
        request.app.state.briefs = BriefCache()
    cache: BriefCache = request.app.state.briefs
    return cache


Briefs = Annotated[BriefCache, Depends(_brief_cache)]


@router.get("/today")
def home(found: Today, briefs: Briefs, ai_off: AiOff) -> Envelope[HomeOut]:
    """Everything HR's first page needs. Its brief is ready at once: rules write it from live data,
    unless the AI has already written one for these same facts."""
    data, known = found
    version = known.version()
    written = None if ai_off else briefs.get(version)
    return ok(HomeOut(**dict(data), brief=written or brief_by_rules(known), version=version))


@router.get("/home-layout")
def my_home_layout(session: DbSession, actor: CurrentActor) -> Envelope[HomeLayoutOut]:
    return ok(HomeLayoutOut(layout=home_layout.saved_layout(session, actor)))


@router.post("/home-layout")
def save_home_layout(body: HomeLayout, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: home_layout.save_layout(change.session, change.actor, body)))


@router.delete("/home-layout")
def reset_home_layout(change: Change) -> Envelope[Saved]:
    return ok(change.run(None, lambda: home_layout.save_layout(change.session, change.actor, None)))


@router.post("/today/brief")
def brief(
    found: Today, briefs: Briefs, session: DbSession, actor: CurrentActor, providers: Providers
) -> Envelope[BriefOut]:
    _, known = found
    if providers and (written := briefs.get(known.version())):
        return ok(written)
    count_ai_use(actor)
    session.close()  # Do not hold a database connection while waiting for the AI.
    return ok(write_brief(known, providers, briefs))
