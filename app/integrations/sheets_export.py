"""Экспорт результатов кампании в xlsx. Ничего не знает о БД и HTTP — только DTO → байты."""

import io
from collections.abc import Sequence
from datetime import UTC

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.domain.enums import FeedbackKind
from app.dto.results import CampaignResults

_KIND_LABELS = {FeedbackKind.TEXT: "текст", FeedbackKind.VOICE: "голос"}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

Cell = str | int | float | None


def _text(value: str | None) -> str | None:
    """Пользовательский текст не должен исполняться как формула при открытии файла."""
    if value and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _number(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def _write(sheet: Worksheet, header: Sequence[str], rows: Sequence[Sequence[Cell]]) -> None:
    sheet.append(list(header))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for row in rows:
        sheet.append(list(row))
    sheet.freeze_panes = "A2"
    for index, title in enumerate(header, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(max(len(title) + 4, 14), 50)


def build_results_workbook(results: CampaignResults) -> bytes:
    criteria = list(results.campaign.criteria)

    summary_header = [
        "Работа",
        "Автор",
        "Ссылка / файл",
        "Отзывов",
        *(f"{criterion.title} (среднее)" for criterion in criteria),
        "Средний балл",
        "Разброс",
    ]
    summary_rows: list[list[Cell]] = []
    review_header = [
        "Работа",
        "Автор",
        "Проверяющий",
        "Дата",
        "Тип",
        *(criterion.title for criterion in criteria),
        "Средний балл отзыва",
        "Комментарий",
        "Расшифровка",
        "Аудио",
    ]
    review_rows: list[list[Cell]] = []

    for result in results.works:
        work = result.work
        title, author = _text(work.title), _text(work.author_name)
        means = {item.criterion_id: item.stats.mean for item in result.criteria}
        summary_rows.append(
            [
                title,
                author,
                _text(work.url or work.file_name),
                len(result.reviews),
                *(_number(means.get(criterion.id)) for criterion in criteria),
                _number(result.overall.mean),
                _number(result.overall.stddev),
            ]
        )
        for review in result.reviews:
            review_rows.append(
                [
                    title,
                    author,
                    _text(review.reviewer_name),
                    review.created_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M"),
                    _KIND_LABELS[review.kind],
                    *(review.scores.get(criterion.id) for criterion in criteria),
                    _number(review.average),
                    _text(review.text),
                    _text(review.transcript),
                    "да" if review.has_audio else "нет",
                ]
            )

    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Сводка"
    _write(summary_sheet, summary_header, summary_rows)
    _write(workbook.create_sheet("Отзывы"), review_header, review_rows)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
