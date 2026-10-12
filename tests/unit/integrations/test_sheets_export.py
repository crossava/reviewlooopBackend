import io
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from openpyxl import load_workbook

from app.domain.aggregation import summarize
from app.domain.enums import FeedbackKind, WorkKind
from app.dto.results import (
    CampaignResults,
    CriterionResult,
    ResultsSummary,
    ReviewResult,
    WorkResult,
)
from app.integrations.sheets_export import build_results_workbook

CRITERIA = [
    SimpleNamespace(id=uuid.uuid4(), title="Полнота", position=0),
    SimpleNamespace(id=uuid.uuid4(), title="Оформление", position=1),
]


def _review(name: str, values: list[int], **fields) -> ReviewResult:
    defaults = {
        "feedback_id": uuid.uuid4(),
        "reviewer_name": name,
        "kind": FeedbackKind.TEXT,
        "text": "Комментарий",
        "transcript": None,
        "has_audio": False,
        "created_at": datetime(2026, 10, 12, 9, 30, tzinfo=UTC),
        "scores": dict(zip((c.id for c in CRITERIA), values, strict=True)),
        "average": sum(values) / len(values),
    }
    return ReviewResult(**(defaults | fields))


def _work(title: str, reviews: list[ReviewResult], **fields) -> WorkResult:
    work = SimpleNamespace(
        id=uuid.uuid4(),
        title=title,
        kind=WorkKind.URL,
        url="https://example.com/doc",
        file_name=None,
        author_name="Аня",
    )
    for key, value in fields.items():
        setattr(work, key, value)
    return WorkResult(
        work=work,
        reviews=reviews,
        criteria=[
            CriterionResult(
                criterion_id=criterion.id,
                title=criterion.title,
                stats=summarize(review.scores[criterion.id] for review in reviews),
            )
            for criterion in CRITERIA
        ],
        overall=summarize(review.average for review in reviews),
    )


def _results(works: list[WorkResult]) -> CampaignResults:
    campaign = SimpleNamespace(id=uuid.uuid4(), title="Курсовые", criteria=CRITERIA)
    summary = ResultsSummary(
        works_total=len(works),
        works_reviewed=sum(1 for work in works if work.reviews),
        reviews_done=sum(len(work.reviews) for work in works),
        reviews_in_progress=0,
        reviews_expected=len(works),
        members_total=2,
        members_joined=2,
    )
    return CampaignResults(campaign=campaign, summary=summary, works=works)


def _sheets(results: CampaignResults) -> tuple[list[tuple], list[tuple]]:
    workbook = load_workbook(io.BytesIO(build_results_workbook(results)))
    assert workbook.sheetnames == ["Сводка", "Отзывы"]
    return (
        list(workbook["Сводка"].iter_rows(values_only=True)),
        list(workbook["Отзывы"].iter_rows(values_only=True)),
    )


def test_headers_list_criteria_in_order() -> None:
    summary, reviews = _sheets(_results([]))

    assert summary == [
        (
            "Работа",
            "Автор",
            "Ссылка / файл",
            "Отзывов",
            "Полнота (среднее)",
            "Оформление (среднее)",
            "Средний балл",
            "Разброс",
        )
    ]
    assert reviews == [
        (
            "Работа",
            "Автор",
            "Проверяющий",
            "Дата",
            "Тип",
            "Полнота",
            "Оформление",
            "Средний балл отзыва",
            "Комментарий",
            "Расшифровка",
            "Аудио",
        )
    ]


def test_work_row_has_rounded_statistics() -> None:
    work = _work(
        "Отчёт", [_review("Иван", [5, 3]), _review("Мария", [4, 3]), _review("Олег", [4, 5])]
    )

    summary, _ = _sheets(_results([work]))

    assert summary[1] == (
        "Отчёт",
        "Аня",
        "https://example.com/doc",
        3,
        4.33,
        3.67,
        4.0,
        0.41,
    )


def test_file_work_shows_file_name_and_unreviewed_work_has_blank_statistics() -> None:
    work = _work("Файл", [], kind=WorkKind.FILE, url=None, file_name="report.pdf")

    summary, reviews = _sheets(_results([work]))

    assert summary[1] == ("Файл", "Аня", "report.pdf", 0, None, None, None, None)
    assert len(reviews) == 1


def test_review_row_has_scores_in_criterion_columns() -> None:
    voice = _review(
        "Мария",
        [2, 5],
        kind=FeedbackKind.VOICE,
        text=None,
        transcript="расшифровка",
        has_audio=True,
    )

    _, reviews = _sheets(_results([_work("Отчёт", [_review("Иван", [5, 3]), voice])]))

    assert reviews[1] == (
        "Отчёт",
        "Аня",
        "Иван",
        "2026-10-12 09:30",
        "текст",
        5,
        3,
        4.0,
        "Комментарий",
        None,
        "нет",
    )
    assert reviews[2][2:8] == ("Мария", "2026-10-12 09:30", "голос", 2, 5, 3.5)
    assert reviews[2][8:] == (None, "расшифровка", "да")


def test_formula_like_text_is_written_as_plain_text() -> None:
    work = _work(
        "=cmd|' /C calc'!A0",
        [_review("+Иван", [5, 3], text='=HYPERLINK("http://evil")', transcript="@SUM(1)")],
        author_name="-Аня",
    )

    summary, reviews = _sheets(_results([work]))

    assert summary[1][:2] == ("'=cmd|' /C calc'!A0", "'-Аня")
    assert reviews[1][2] == "'+Иван"
    assert reviews[1][8:10] == ('\'=HYPERLINK("http://evil")', "'@SUM(1)")


def test_control_characters_do_not_break_the_export() -> None:
    work = _work(
        "Отчёт\x01",
        [_review("Иван\x0b", [5, 3], text="хорошо\x00, но\x1f есть вопросы", transcript="\x08")],
        author_name="Аня\x0c",
    )

    summary, reviews = _sheets(_results([work]))

    assert summary[1][:2] == ("Отчёт", "Аня")
    assert reviews[1][2] == "Иван"
    assert reviews[1][8] == "хорошо, но есть вопросы"
    assert reviews[1][9] is None


def test_very_long_text_is_cut_with_a_visible_mark() -> None:
    work = _work("Отчёт", [_review("Иван", [5, 3], text="я" * 40_000)])

    _, reviews = _sheets(_results([work]))

    assert len(reviews[1][8]) <= 32_767
    assert reviews[1][8].endswith("… (обрезано)")


def test_criterion_titles_in_headers_are_escaped() -> None:
    results = _results([])
    results.campaign.criteria = [SimpleNamespace(id=uuid.uuid4(), title="=1+1", position=0)]

    summary, reviews = _sheets(results)

    assert summary[0][4] == "'=1+1 (среднее)"
    assert reviews[0][5] == "'=1+1"
