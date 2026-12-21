"""render_context: how node outputs become citable blocks in an AI lens prompt."""

import pandas as pd
import pytest
from lensgraph.citations import citable_ids
from lensgraph.context import MIXED_SCALE_NOTE, render_context, unavailable_inputs
from lensgraph.types import Absent
from toy.nodes import ToxNote


def test_render_context_frame_truncation():
    frame = pd.DataFrame({"t": range(100), "v": [x * 2 for x in range(100)]})
    text = render_context({"assay": frame}, max_rows=5)
    assert "### [assay]" in text
    assert "(showing last 5 of 100 rows)" in text
    assert "99,198" in text and "95,190" in text
    assert "94,188" not in text


def test_render_context_small_frame_has_no_truncation_note():
    assert "showing last" not in render_context({"assay": pd.DataFrame({"t": [1, 2]})})


def test_render_context_absent_input_is_not_available_and_not_citable():
    inputs = {"growth_rate": 0.5, "tox_notes": Absent(reason="upstream 'tox_notes' failed: boom")}
    text = render_context(inputs)
    assert "### tox_notes: NOT AVAILABLE (upstream 'tox_notes' failed: boom)" in text
    assert "### [tox_notes]" not in text
    assert unavailable_inputs(inputs) == {"tox_notes"}


def test_render_context_empty_list_is_not_available():
    assert unavailable_inputs({"tox_notes": [], "growth_rate": 1.0}) == {"tox_notes"}
    assert "### tox_notes: NOT AVAILABLE" in render_context({"tox_notes": []})


def test_render_context_list_items_one_block_each_ordered_by_input_name():
    notes = [ToxNote(id="a", text="first"), ToxNote(id="b", text="second")]
    text = render_context({"tox_notes": notes, "growth_rate": 0.25})
    assert text.index("### [growth_rate]") < text.index("### [tox_notes]")
    assert text.index("### [tox_notes[a]]") < text.index("### [tox_notes[b]]")
    assert '"text":"first"' in text


def test_render_context_model_renders_one_block_per_field_id():
    text = render_context({"note": ToxNote(id="a", text="hello")})
    assert "### [note]" in text and "### [note.id]" in text and "### [note.text]" in text


def test_every_citable_id_has_a_block():
    inputs = {
        "growth_rate": 0.5,
        "tox_notes": [ToxNote(id="n1", text="x"), ToxNote(id="n2", text="y")],
        "note": ToxNote(id="z", text="w"),
        "frame": pd.DataFrame({"a": [1]}),
    }
    text = render_context(inputs)
    for cid in citable_ids(inputs):
        if cid == "frame.a":  # frame columns share the frame's block
            continue
        assert f"### [{cid}]" in text


def test_render_context_frame_header_lists_citable_columns():
    text = render_context({"fund": pd.DataFrame({"net_income": [1], "cash": [2]})})
    assert "### [fund]\nCite a column as fund.<column>: fund.cash, fund.net_income" in text


def test_render_context_depth_notes_are_appended():
    text = render_context({"growth_rate": 1.0}, {"tox_notes": "tox_notes: 1 of 3 desired items"})
    assert "tox_notes: 1 of 3 desired items" in text


@pytest.mark.parametrize("value", [1.5, "plain text", [1, 2, 3]])
def test_render_context_plain_values(value):
    assert "### [x]" in render_context({"x": value})


def _culture_units():
    from lensgraph.units import unit_of
    from toy.unit_models import Culture

    return {f"culture.{f}": u for f in Culture.model_fields if (u := unit_of(Culture, f))}


def test_evidence_formats_unit_fields():
    from toy.unit_models import Culture

    culture = Culture(yield_frac=0.153, doubling=3.5, fold=2.0, volume=12_300_000, vessel="L")
    text = render_context({"culture": culture}, units=_culture_units())
    assert "### [culture.yield_frac]\n\"15.3%\"" in text
    assert "### [culture.doubling]\n\"3.5 h\"" in text
    assert "### [culture.volume]\n\"L 12.3m\"" in text  # prefix_field read from the sibling field
    assert "### [culture.stable]\ntrue" in text and "### [culture.vessel]\n\"L\"" in text
    assert "### [culture.yield_frac]\n\"15.3%\"" in text
    assert "0.153" not in text


def test_evidence_without_units_is_raw():
    from toy.unit_models import Culture

    assert "0.153" in render_context({"culture": Culture(yield_frac=0.153)})


def test_none_unit_field_stays_null():
    from toy.unit_models import Culture

    text = render_context({"culture": Culture()}, units=_culture_units())
    assert "### [culture.yield_frac]\nnull" in text


def test_frame_cells_formatted_headers_unchanged():
    from lensgraph.units import FRACTION

    frame = pd.DataFrame({"ret": [0.05, -0.0004], "label": ["a", "b"]})
    text = render_context({"px": frame}, units={"px.ret": FRACTION})
    assert text.splitlines()[2] == "ret,label"  # line 1 is the column-citation note
    assert "5%,a" in text and "-0.04%,b" in text
    assert "0.05" not in text
    assert frame["ret"].tolist() == [0.05, -0.0004]  # the input frame is not mutated


def test_list_items_without_ids_are_formatted():
    import json

    from lensgraph.units import FRACTION
    from pydantic import BaseModel

    class Row(BaseModel):
        ret: float

    text = render_context({"rows": [Row(ret=0.05), Row(ret=0.1)]}, units={"rows.ret": FRACTION})
    assert json.loads(text.split("\n", 1)[1]) == [{"ret": "5%"}, {"ret": "10%"}]


# --- metric-major frames (TASK-114) -------------------------------------------------------


def _periods() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "period_end": pd.to_datetime(["2022-09-30", "2023-09-30"]),
            "period_type": ["annual", "annual"],
            "currency": ["USD", "USD"],
            "revenue": [394e9, 383e9],
            "cash": [None, 62e9],
            "suspect": [False, True],
        }
    )


def _money_units():
    from lensgraph.units import Unit

    money = Unit(id="money", style="compact", prefix_field="currency")
    return {"fund.revenue": money, "fund.cash": money}


def test_indexed_frame_renders_one_row_per_field_and_column_per_index_value():
    text = render_context(
        {"fund": _periods()}, units=_money_units(), frame_index={"fund": "period_end"}
    )
    lines = text.splitlines()
    assert lines[0] == "### [fund]"
    header = next(line for line in lines if line.startswith("| field"))
    assert "2022-09-30" in header and "2023-09-30" in header
    revenue = next(line for line in lines if line.startswith("| revenue"))
    assert (
        "394" in revenue and "383" in revenue and "USD bn" in revenue
    )  # scale and currency in the unit cell
    assert "period_end,period_type" not in text  # no CSV


def test_indexed_frame_missing_cell_is_explicit_marker():
    text = render_context(
        {"fund": _periods()}, units=_money_units(), frame_index={"fund": "period_end"}
    )
    cash = next(line for line in text.splitlines() if line.startswith("| cash"))
    assert "—" in cash and "62" in cash


def test_indexed_frame_hoists_constant_columns_and_shared_unit():
    text = render_context(
        {"fund": _periods()}, units=_money_units(), frame_index={"fund": "period_end"}
    )
    assert "period_type=annual" in text and "currency=USD" in text
    assert not any(line.startswith(("| period_type", "| currency")) for line in text.splitlines())
    assert (
        "USD 394" not in text and "USD 383" not in text
    )  # the currency is not repeated in every cell
    assert next(
        line for line in text.splitlines() if line.startswith("| suspect")
    )  # varying column stays


def test_indexed_frame_keeps_column_citation_note_and_truncation_note():
    text = render_context({"fund": _periods()}, max_rows=1, frame_index={"fund": "period_end"})
    assert "Cite a column as fund.<column>:" in text
    assert "(showing last 1 of 2 rows)" in text
    assert "2022-09-30" not in text


def test_frame_without_declared_index_renders_as_csv():
    frame = _periods()
    text = render_context({"fund": frame})
    assert text.splitlines()[2].startswith("period_end,period_type")
    assert "| field" not in text


def test_indexed_frame_with_duplicate_index_values_falls_back_to_csv():
    frame = pd.concat([_periods(), _periods()])
    text = render_context({"fund": frame}, frame_index={"fund": "period_end"})
    assert "| field" not in text and "period_end,period_type" in text


def test_model_fields_are_not_repeated_in_node_block():
    text = render_context({"note": ToxNote(id="abc-unique", text="hello-unique")})
    assert text.count("abc-unique") == 1 and text.count("hello-unique") == 1


def test_model_node_block_keeps_noncitable_fields_only():
    from pydantic import BaseModel

    class Inner(BaseModel):
        x: int

    class Outer(BaseModel):
        label: str
        inner: Inner

    text = render_context({"o": Outer(label="L1", inner=Inner(x=7))})
    assert text.count('"L1"') == 1  # label only in `o.label`
    assert '"x":7' in text.replace(" ", "")  # the non-citable nested model stays visible
    assert "### [o.label]" in text and "### [o.inner]" not in text


def test_frame_index_declared_on_the_frame_model_is_read_back():
    import pandera.pandas as pa
    from lensgraph.units import frame_index_of
    from pandera.typing import Series

    class Dated(pa.DataFrameModel):
        day: Series[str]
        v: Series[float]

        class Config:
            metadata = {"index": "day"}  # noqa: RUF012

    class Plain(pa.DataFrameModel):
        day: Series[str]

    assert frame_index_of(Dated) == "day"
    assert frame_index_of(Plain) is None
    assert frame_index_of(ToxNote) is None  # not a frame model


def _row(text: str, field: str) -> list[str]:
    """The cells of `field`'s row in a metric-major table."""
    line = next(ln for ln in text.splitlines() if ln.startswith(f"| {field} |"))
    return [c.strip() for c in line.strip("|").split("|")]


def test_indexed_frame_constant_unit_column_stays_formatted_in_table():
    frame = _periods().assign(revenue=394e9)
    text = render_context({"fund": frame}, units=_money_units(), frame_index={"fund": "period_end"})
    assert _row(text, "revenue") == ["revenue", "USD bn", "394", "394"]
    assert "revenue=" not in text


def test_indexed_frame_all_null_column_shows_marker_not_none():
    frame = _periods().assign(cash=None)
    text = render_context({"fund": frame}, units=_money_units(), frame_index={"fund": "period_end"})
    assert _row(text, "cash")[2:] == ["—", "—"]
    assert "cash=" not in text and "None" not in text and "nan" not in text.lower()


def test_indexed_frame_single_row_keeps_every_field_formatted():
    text = render_context(
        {"fund": _periods()}, max_rows=1, units=_money_units(), frame_index={"fund": "period_end"}
    )
    assert "Same in every column" not in text
    assert _row(text, "revenue")[2:] == ["USD 383bn"]
    assert _row(text, "cash")[2:] == ["USD 62bn"]
    assert _row(text, "period_type")[2:] == ["annual"]
    assert "383000000000" not in text


def _scaled_render(assets: float, liabilities: float, **extra) -> str:
    """A two-money-column indexed frame rendered metric-major."""
    from lensgraph.units import Unit

    money = Unit(id="money", style="compact", prefix_field="currency")
    frame = pd.DataFrame(
        {
            "period_end": ["2022", "2023"],
            "currency": ["USD", "USD"],
            "assets": [assets, assets * 2],
            "liabilities": [liabilities, liabilities * 2],
            **extra,
        }
    )
    units = {"t.assets": money, "t.liabilities": money}
    return render_context({"t": frame}, units=units, frame_index={"t": "period_end"})


def test_metric_major_mixed_row_scales_adds_scale_note():
    text = _scaled_render(5e9, 5e6)
    assert _row(text, "assets")[1] == "USD bn" and _row(text, "liabilities")[1] == "USD m"
    lines = text.splitlines()
    first = next(i for i, ln in enumerate(lines) if ln.startswith("One column per"))
    assert lines[first + 1] == MIXED_SCALE_NOTE
    assert text.count(MIXED_SCALE_NOTE) == 1


def test_metric_major_single_scale_has_no_scale_note():
    text = _scaled_render(5e9, 7e9)
    assert MIXED_SCALE_NOTE not in text
    assert "One column per period_end" in text and "own scale" not in text


def test_metric_major_unhoisted_row_does_not_count_as_a_scale():
    # a row without a shared suffix (raw column, no unit) adds no scale to the count
    text = _scaled_render(5e9, 7e9, flag=[1, 2])
    assert MIXED_SCALE_NOTE not in text
