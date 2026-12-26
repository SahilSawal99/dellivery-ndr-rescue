"""What a customer sees behind their link, in a real browser. Most of them are on a phone."""
import re

import pytest
from playwright.sync_api import expect

PHONE = {"width": 390, "height": 844}


def write(page, text):
    page.locator("#text").fill(text)
    page.locator("#text").press("Enter")


def test_a_booking_is_shown_only_after_the_tms_has_it(desk, open_page):
    page = open_page(desk.link("A1"), **PHONE)
    write(page, "tomorrow evening")
    expect(page.locator("#messages")).to_contain_text("Please confirm")
    expect(page.locator("#ticket")).to_be_hidden()
    assert desk.writes("A1") == []
    page.get_by_role("button", name="Yes, correct").click()
    expect(page.locator("#ticket")).to_contain_text("Your delivery is booked")
    expect(page.locator("#ticket")).to_contain_text("Tuesday 22 Dec, evening")
    assert desk.writes("A1") == ["REATTEMPT_SCHEDULED"]


def test_no_ticket_and_no_done_while_the_tms_is_silent(desk, open_page):
    page = open_page(desk.link("A1"), **PHONE)
    write(page, "tomorrow evening")
    expect(page.get_by_role("button", name="Yes, correct")).to_be_visible()
    desk.tms.faults = ["500"] * 40
    page.get_by_role("button", name="Yes, correct").click()
    expect(page.locator("#messages")).to_contain_text("it is not confirmed yet", timeout=30_000)
    expect(page.locator("#ticket")).to_be_hidden()
    expect(page.locator("#messages")).not_to_contain_text("Your delivery is booked")


def test_a_message_says_when_it_has_arrived(desk, open_page):
    page = open_page(desk.link("A1"), **PHONE)
    write(page, "hello")
    expect(page.locator(".bubble.right").last).to_contain_text("Received")


def test_a_message_that_was_lost_is_given_back(desk, open_page):
    page = open_page(desk.link("A1"), **PHONE)
    page.locator("#human").wait_for()
    page.route("**/api/chat/messages", lambda route: route.abort())
    write(page, "tomorrow evening")
    expect(page.locator("#notice")).to_contain_text("We could not tell if that was received")
    page.clock.run_for(4000)
    expect(page.locator("#notice")).to_contain_text("did not reach us")
    expect(page.locator("#text")).to_have_value("tomorrow evening")
    expect(page.locator("#messages")).not_to_contain_text("Received")


@pytest.mark.parametrize(("language", "button"), [("en", "Talk to a person"), ("hi", "किसी व्यक्ति से बात करें"), ("ta", "ஒருவருடன் பேச")])
def test_one_tap_brings_a_person(desk, open_page, language, button):
    desk.customer("L1", language=language)
    page = open_page(desk.link("L1"), **PHONE)
    page.get_by_role("button", name=button).click()
    expect(page.get_by_role("button", name=button)).to_be_hidden()
    expect(page.locator(".bubble:not(.right)")).to_have_count(2)
    assert desk.service_status("L1") == "needs_desk"


def test_half_an_answer_is_asked_for_the_rest(desk, open_page):
    page = open_page(desk.link("A1"), **PHONE)
    write(page, "tomorrow")
    expect(page.locator(".bubble:not(.right)").last).to_contain_text("What time on Tuesday 22 Dec")
    expect(page.locator("#answers button")).to_have_text(["morning", "afternoon", "evening"])


def test_after_stop_nobody_can_write(desk, open_page):
    page = open_page(desk.link("A1"), **PHONE)
    write(page, "STOP")
    expect(page.locator("#notice")).to_contain_text("We will not message you again")
    expect(page.locator("#composer")).to_be_hidden()
    expect(page.locator("#human")).to_be_hidden()


def test_a_wrong_link_shows_nothing(desk, open_page):
    page = open_page(f"{desk.url}/chat#not-a-key", **PHONE)
    expect(page.locator("#notice")).to_contain_text("not valid")
    expect(page.locator(".bubble")).to_have_count(0)


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_it_fits_every_screen(desk, open_page, width):
    page = open_page(desk.link("B1"), width=width, height=700)
    expect(page.locator("#ticket")).to_be_visible()
    expect(page.locator("#composer button")).to_be_in_viewport()
    expect(page.locator("#human")).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_the_front_page_answers(desk, open_page):
    page = open_page(desk.url)
    expect(page).to_have_title(re.compile("Dellivery"))
    page.get_by_label("Answer as the customer").fill("don't come tomorrow, and leave it with the guard at gate 2")
    page.keyboard.press("Enter")
    expect(page.locator("#trace")).to_contain_text("Not Tuesday 22 Dec")
    expect(page.locator("#trace")).to_contain_text("with the guard, gate 2")
    page.get_by_label("Answer as the customer").fill("Wednesday evening")
    page.keyboard.press("Enter")
    expect(page.locator("#trace")).to_contain_text("Wednesday 23 Dec, evening")
    expect(page.locator("#trace")).to_contain_text("Nothing, until the customer says yes")


def test_after_the_yes_the_front_page_says_what_a_real_chat_does_now(desk, open_page):
    page, before = open_page(desk.url), {name: desk.writes(name) for name in desk.ids}
    box = page.get_by_label("Answer as the customer")
    for text in ("wednesday evening", "yes"):
        box.fill(text)
        page.keyboard.press("Enter")
        expect(page.locator("#talked .bubble.right").last).to_have_text(text)
        expect(page.locator("#talked .typing")).to_have_count(0)
    expect(page.locator("#talked .aside")).to_contain_text("only once the TMS confirms it")
    box.fill("thanks")
    page.keyboard.press("Enter")
    expect(page.locator("#talked .aside").last).to_contain_text("has ended")
    box.fill("I never ordered this")  # and a new one begins, with nothing of the old
    page.keyboard.press("Enter")
    expect(page.locator("#talked .bubble.right")).to_have_text(["I never ordered this"])
    assert {name: desk.writes(name) for name in desk.ids} == before  # nothing was changed


def test_with_the_keyboard_an_example_brings_you_to_its_answer(desk, open_page):
    page = open_page(desk.url)
    page.get_by_role("button", name="parso subah theek hai").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_label("Answer as the customer")).to_be_focused()
    expect(page.locator("#trace")).to_contain_text("Wednesday 23 Dec, morning")


@pytest.mark.parametrize("width", [360, 390])
def test_the_front_page_fits_a_small_phone_and_says_its_name(desk, open_page, width):
    page = open_page(desk.url, width=width, height=740)
    expect(page.locator(".top .brand strong")).to_be_visible()
    button, field = (page.locator(place).first.bounding_box() for place in (".field button", ".field"))
    assert button["x"] + button["width"] <= field["x"] + field["width"] and page.evaluate("document.documentElement.scrollWidth") <= width
