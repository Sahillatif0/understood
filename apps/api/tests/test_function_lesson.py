from app.experience.function_lesson import function_lesson


def test_walkthrough_keeps_form_reads_and_branch_outcomes_separate():
    source = """@bp.route('/edit')
def update():
    \"\"\"Update a draft.\"\"\"
    name = request.form['name']
    if not name:
        flash('Name required.')
    else:
        db.commit()
        return redirect('/')
    return render_template('edit.html')
"""
    result = function_lesson(source, 1)
    assert result["name"] == "update"
    assert result["purpose"] == "Update a draft."
    assert result["form_fields"] == ["name"]
    decision = result["steps"][1]
    assert decision["line"] == 5
    assert decision["label"] == "Check whether name is empty or false"
    assert "Name required" in decision["yes"][0]["label"]
    assert "db.commit()" in decision["no"][0]["label"]
    assert "redirect" in decision["no"][1]["label"]
    assert "render_template" in result["steps"][2]["label"]


def test_walkthrough_can_find_a_function_from_an_inner_search_excerpt():
    source = """def size(value, *, digits=1):
    factor = 1
    # This note explains the threshold.
    if value > 99:
        factor += 1
    return factor
"""
    result = function_lesson(source, 5)
    assert result["parameters"] == ["value", "digits"]
    assert result["steps"][1]["note"] == "This note explains the threshold."
    assert result["steps"][1]["yes"][0]["label"] == "Add 1 to factor"
    assert function_lesson(source, 100) is None
    assert function_lesson("not valid python ;!", 1) is None
