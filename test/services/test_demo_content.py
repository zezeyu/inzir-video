from app.services import demo_content


def test_every_template_provides_usable_demo_content():
    for template_id in ("general", "renovation", "enterprise", "knowledge"):
        demo = demo_content.get_demo_content(template_id)
        assert demo.subject.strip()
        assert demo.script.strip()
        assert demo.search_terms
        assert all(term.strip() for term in demo.search_terms)


def test_unknown_template_falls_back_to_general_demo():
    assert demo_content.get_demo_content("not-a-template") == (
        demo_content.get_demo_content("general")
    )
    assert demo_content.get_demo_content(None) == demo_content.get_demo_content("")


def test_demo_content_differs_per_template():
    subjects = {
        demo_content.get_demo_content(template_id).subject
        for template_id in ("general", "renovation", "enterprise", "knowledge")
    }
    assert len(subjects) == 4
