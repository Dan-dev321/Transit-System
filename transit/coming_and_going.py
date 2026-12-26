"""How many people travel into and out of the circle on one day.

There are three numbers, each a percentage of the residents:
  work_in    people from outside who come in to work or study
  visitors   people from outside who come for the shops, food and sights
  leaving    residents who go elsewhere to work or study

Any of them can be set by hand. Those that aren't are estimated here.
"""
from dataclasses import dataclass, field

from transit import assumptions as guess
from transit.day_types import LEISURE_TRIPS, SHOPPING, STUDY, WORK

MOST_PERCENT = {"work_in": 100, "visitors": 500, "leaving": 100}


@dataclass
class Settings:
    """The person's own numbers for a place. None means "estimate for me"."""
    work_in: float | None = None
    visitors: float | None = None
    leaving: float | None = None
    changed: dict[str, float] = field(default_factory=dict)     # anything else, see settings.py


@dataclass
class Flow:
    """One of the three numbers, once it has been settled."""
    percent: float
    people: float
    automatic: bool
    reason: str


@dataclass
class ComingAndGoing:
    work_in: Flow
    visitors: Flow
    leaving: Flow
    study_share_in: float           # the part of work_in who are pupils and students
    study_share_leaving: float


def settle(settings: Settings, residents: float, outings: dict[str, float],
           capacity: dict[str, float], has_gateways: bool) -> ComingAndGoing:
    """Combine the person's numbers with estimates for the rest.

    `outings` is how many residents go out for each purpose, and `capacity` is how
    many people the places inside the circle can take.
    """
    if not has_gateways or residents <= 0:
        reason = "No main roads or stations cross the edge." if residents > 0 else "Nobody lives here."
        none = Flow(0, 0, True, reason)
        return ComingAndGoing(none, none, none, 0, 0)

    workers, students = outings.get(WORK, 0), outings.get(STUDY, 0)
    # Only some of the people with a job here are at work on any one day.
    jobs = capacity.get(WORK, 0) * _attendance(workers, residents, guess.WORKER)
    places = capacity.get(STUDY, 0) * _attendance(students, residents, guess.STUDENT)

    workers_staying = min(workers, jobs) * (1 - guess.WORK_ELSEWHERE)
    students_staying = min(students, places) * (1 - guess.STUDY_ELSEWHERE)
    workers_in, students_in = jobs - workers_staying, places - students_staying
    workers_out, students_out = workers - workers_staying, students - students_staying

    visits = {purpose: capacity.get(purpose, 0) for purpose in (SHOPPING, LEISURE_TRIPS)}
    visitors = sum(max(0, visits[purpose] - outings.get(purpose, 0)) for purpose in visits)

    def flow(name: str, estimate: float, reason: str) -> Flow:
        chosen = getattr(settings, name)
        if chosen is not None:
            return Flow(chosen, chosen / 100 * residents, False, "Set by you.")
        percent = min(100 * estimate / residents, MOST_PERCENT[name])
        return Flow(percent, percent / 100 * residents, True, reason)

    leaving = flow("leaving", workers_out + students_out, _compare(
        workers + students, "residents work or study", jobs + places, "could do so here"))
    # Nobody can leave for work or study who doesn't work or study.
    if leaving.people > workers + students:
        leaving.people = workers + students
        leaving.reason += f" Limited to the {leaving.people:,.0f} residents who work or study on this day."

    return ComingAndGoing(
        work_in=flow("work_in", workers_in + students_in, _compare(
            jobs + places, "people are needed at work or school", workers + students, "residents could go")),
        visitors=flow("visitors", visitors, _compare(
            sum(visits.values()), "visits a day could be made to shops, food and leisure",
            sum(outings.get(purpose, 0) for purpose in visits), "are by residents")),
        leaving=leaving,
        study_share_in=_share(students_in, workers_in),
        study_share_leaving=_share(students_out, workers_out),
    )


def _attendance(outings: float, residents: float, group: str) -> float:
    """The share of a group that goes in on this day."""
    return outings / (residents * guess.GROUP_SHARES[group])


def _share(part: float, rest: float) -> float:
    return part / (part + rest) if part + rest > 0 else 0


def _compare(first: float, first_words: str, second: float, second_words: str) -> str:
    return f"About {_rounded(first)} {first_words}, and {_rounded(second)} {second_words}."


def _rounded(number: float) -> str:
    """Rough guesses shouldn't look exact, so 12,345 becomes 12,300."""
    size = 100 if number >= 1000 else 10
    return f"{round(number / size) * size:,}"
