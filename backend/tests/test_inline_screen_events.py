from app.services.contract_generation import inline_event_attributes


def test_dynamic_markup_cannot_call_scoped_handler():
    assert inline_event_attributes({'javascript':'row.innerHTML = `<button onclick="change(${index})">Change</button>`;'})==['onclick']


def test_static_markup_event_is_detected():
    assert inline_event_attributes({'html':'<form onsubmit="save()">'})==['onsubmit']


def test_element_listener_and_assignment_are_permitted():
    assert inline_event_attributes({'html':'<button id="change">Change</button>',
        'javascript':'button.onclick=change; button.addEventListener("click",change);'})==[]
