import pytest

from app.ml.ingestion import (
    DataIngestionError,
    DataValidationError,
    Severity,
    raise_on_errors,
    read_customer_csv,
    validate,
)


def found(issues):
    return {(issue.severity.value, issue.rule, issue.column) for issue in issues}


def test_valid_file_has_no_issues(make_raw):
    assert validate(make_raw({}, {"Churn": "Yes"})) == []


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"Contract": "Weekly"}, ("error", "unknown_category", "Contract")),
        ({"Contract": None}, ("warning", "missing_value", "Contract")),
        ({"MonthlyCharges": "abc"}, ("error", "not_a_number", "MonthlyCharges")),
        ({"MonthlyCharges": "-1"}, ("error", "out_of_range", "MonthlyCharges")),
        ({"MonthlyCharges": "inf"}, ("error", "out_of_range", "MonthlyCharges")),
        ({"tenure": "2.5"}, ("error", "not_whole_number", "tenure")),
        ({"TotalCharges": None}, ("warning", "missing_value", "TotalCharges")),
        ({"customerID": None}, ("error", "missing_id", "customerID")),
        ({"Churn": "Maybe"}, ("error", "unknown_category", "Churn")),
        ({"Churn": None}, ("error", "missing_target", "Churn")),
        ({"InternetService": "No"}, ("error", "inconsistent_service", "TechSupport")),
        ({"PhoneService": "No"}, ("error", "inconsistent_service", "MultipleLines")),
    ],
)
def test_each_rule_reports_its_problem(make_raw, override, expected):
    assert expected in found(validate(make_raw({}, override)))


def test_all_problems_are_reported_together(make_raw):
    issues = validate(make_raw({"Contract": "Weekly", "tenure": "abc"}))
    assert {issue.rule for issue in issues} == {"unknown_category", "not_a_number"}


def test_missing_column_is_named(make_raw):
    issues = validate(make_raw().drop(columns=["Contract", "tenure"]))
    assert [issue.rule for issue in issues] == ["missing_column"]
    assert "Contract" in issues[0].message
    assert "tenure" in issues[0].message


def test_header_without_rows_is_an_error(make_raw):
    assert [issue.rule for issue in validate(make_raw().iloc[0:0])] == ["no_rows"]


def test_customers_to_score_do_not_need_an_outcome(make_raw):
    unlabelled = make_raw().drop(columns="Churn")
    assert validate(unlabelled, require_target=False) == []
    assert [issue.rule for issue in validate(unlabelled)] == ["missing_column"]


def test_exact_copy_is_a_warning_but_conflicting_id_is_an_error(make_raw):
    same_id = {"customerID": "0001-DUPES"}
    copies = validate(make_raw(same_id, same_id))
    assert found(copies) == {("warning", "duplicate_row", "customerID")}

    conflict = validate(make_raw(same_id, same_id | {"tenure": "13"}))
    assert found(conflict) == {("error", "conflicting_id", "customerID")}
    assert conflict[0].row_count == 2


def test_raise_on_errors_ignores_warnings(make_raw):
    raise_on_errors(validate(make_raw({"TotalCharges": None})))
    with pytest.raises(DataValidationError) as caught:
        raise_on_errors(validate(make_raw({"TotalCharges": None, "Contract": "Weekly"})))
    assert [issue.severity for issue in caught.value.issues] == [Severity.ERROR]


def test_reader_strips_spaces_and_marks_blanks_missing(tmp_path, make_raw):
    path = tmp_path / "customers.csv"
    make_raw({"TotalCharges": " ", "gender": " Male "}).to_csv(path, index=False)
    frame = read_customer_csv(path)
    assert frame["TotalCharges"].isna().all()
    assert frame.loc[0, "gender"] == "Male"
    assert frame.loc[0, "InternetService"] == "DSL"


@pytest.mark.parametrize("content", [b"", b'a,b\n1,2,3,4\n"broken', b"a,b\n\xff\xfe,1\n"])
def test_unreadable_files_raise_a_clear_error(tmp_path, content):
    path = tmp_path / "broken.csv"
    path.write_bytes(content)
    with pytest.raises(DataIngestionError):
        read_customer_csv(path)


def test_missing_file_raises_a_clear_error(tmp_path):
    with pytest.raises(DataIngestionError, match="not found"):
        read_customer_csv(tmp_path / "nowhere.csv")
