"""What a colleague at the desk does, in a real browser: from the sign-in to the figures."""
import re

import pytest
from playwright.sync_api import expect

from browser_tests.conftest import NOW, PASSWORDS, SECRET, code_now


def rows(page):
    return page.locator("#list .row")


def row(page, brand):
    return rows(page).filter(has_text=brand)


# -- signing in ------------------------------------------------------------------------

def test_a_wrong_password_says_so_and_the_right_one_opens_the_dashboard(desk, open_page):
    page = open_page(f"{desk.url}/console")
    page.get_by_label("Password").fill("not this one")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert").first).to_have_text("Wrong name or password.")
    page.get_by_label("Password").fill(PASSWORDS[""])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    expect(page.locator("#gate")).to_be_hidden()


def test_a_login_with_a_code_asks_for_it_after_the_password(make_desk, open_page):
    desk = make_desk(ops_totp=f"fatima={SECRET}")
    page = open_page(f"{desk.url}/console")
    page.get_by_label("Name", exact=True).fill("fatima")
    page.get_by_label("Password").fill(PASSWORDS["fatima"])
    expect(page.get_by_label("Code from your phone")).to_be_hidden()
    page.get_by_role("button", name="Sign in").click()
    page.get_by_label("Code from your phone").fill(code_now())
    page.get_by_role("button", name="Sign in").click()
    expect(page.locator("#console")).to_be_visible()


def test_when_the_session_ends_the_page_says_so_and_brings_you_back(desk, sign_in):
    page = sign_in(desk, "anil", place=f"#{desk.ids['C1']}")
    expect(page.locator("#talk h2")).to_be_visible()
    page.context.clear_cookies()
    page.clock.run_for(5000)  # the next look for news
    expect(page.locator("#sign-in-error")).to_contain_text("Your session has ended")
    expect(page.locator("#list .row")).to_have_count(0)  # nothing of a customer stays behind it
    page.get_by_label("Password").fill(PASSWORDS["anil"])
    page.get_by_label("Name", exact=True).fill("anil")
    page.get_by_role("button", name="Sign in").click()
    expect(page.locator("#talk h2")).to_be_visible()


# -- the dashboard ------------------------------------------------------------------------

def test_the_dashboard_shows_what_waits_and_each_figure_opens_its_list(desk, sign_in):
    page = sign_in(desk)
    now = page.get_by_label("Right now").get_by_role("button")
    expect(now).to_have_count(8)
    expected = {"Open cases": 2, "Urgent": 1, "Late or soon late": 0, "Customers replied": 3, "With the agent": 1, "With people": 1,
                "Booked, not delivered yet": 1, "Delivered": 1}
    for name, count in expected.items():
        figure = now.filter(has_text=re.compile(rf"^\d+{name}$"))
        expect(figure).to_have_text(f"{count}{name}")
        figure.click()
        expect(rows(page)).to_have_count(count)
        page.locator("#to-dashboard").click()


def test_a_booking_is_never_shown_as_a_delivery(desk, sign_in):
    page = sign_in(desk)
    card = lambda name: page.locator("#cards .figure").filter(has=page.get_by_text(name, exact=True)).locator(".value")
    expect(card("Booked again")).to_have_text("2")
    expect(card("Delivered")).to_have_text("1")


def test_the_figures_follow_the_brand_and_the_days(desk, sign_in):
    page = sign_in(desk)
    contacted = page.locator("#funnel .step").filter(has_text="Contacted").locator("b")
    expect(contacted).to_have_text("4")
    page.get_by_label("Results for").select_option("Plum")
    expect(contacted).to_have_text("2")
    page.get_by_label("Which days").select_option("own")
    page.get_by_label("Until, included").fill("2026-12-20")
    expect(contacted).to_have_text("0")
    expect(page.locator("#matrix")).to_contain_text("No customers yet.")
    page.get_by_label("Which days").select_option("1")
    expect(contacted).to_have_text("2")


def test_results_by_city(desk, sign_in):
    page = sign_in(desk)
    page.get_by_role("button", name="City").click()
    expect(page.locator("#matrix tbody th")).to_have_text(["Pune", "Mumbai"])
    expect(page.locator("#matrix")).to_contain_text("does not tell us which courier")


# -- the charts, and the cases behind them ------------------------------------------------------

def cases(page):
    return page.locator("#cases-list .case")


def test_a_click_on_a_chart_shows_its_cases_and_a_second_click_all_again(desk, sign_in):
    page = sign_in(desk)
    expect(cases(page)).to_have_count(4)
    expect(cases(page).first).to_contain_text("Plum")  # they wait for a person, so they come first
    expect(cases(page).first).to_contain_text("It waits for a person, because they asked for one.")
    legend = page.locator("#day-legend")
    for name, count in {"Delivered": 1, "Booked": 1, "Still open": 2}.items():
        part = legend.get_by_role("button", name=name)
        expect(part).to_have_text(f"{name}{count}")
        part.click()
        expect(cases(page)).to_have_count(count)
        expect(page.locator("#chips")).to_have_text(f"Now: {name}")
        part.click()
        expect(cases(page)).to_have_count(4)
    expect(page.locator("#chips")).to_be_hidden()


def test_picks_have_to_fit_together_and_each_can_be_taken_away(desk, sign_in):
    page = sign_in(desk)
    page.get_by_role("group", name="Split the results by").get_by_role("button", name="Brand").click()
    plum = page.locator('#by-group [data-value="Plum"]')
    expect(plum).to_have_accessible_name("Plum: 2 cases. delivered 1, still open 1")
    plum.locator(".name").click()
    expect(cases(page)).to_have_count(2)
    plum.locator('[data-stage="delivered"]').click()
    expect(cases(page)).to_have_count(1)
    expect(cases(page)).to_contain_text("The parcel was delivered on")
    page.locator("#chips").get_by_role("button", name="Brand: Plum").click()
    expect(page.locator("#chips .chip")).to_have_text(["Now: Delivered"])
    page.locator("#day-legend").get_by_role("button", name="Booked").click()
    page.locator('#by-group [data-value="Plum"] .name').click()
    expect(page.locator("#cases-list")).to_contain_text("No case fits all of these")
    page.get_by_role("button", name="Clear all").click()
    expect(cases(page)).to_have_count(4)


def test_a_case_in_short_opens_its_conversation_with_the_same_words(desk, sign_in):
    page = sign_in(desk)
    told = cases(page).first.locator(".story").inner_text()
    cases(page).first.click()
    expect(page.locator("#talk h2")).to_be_visible()
    expect(page.locator("#side .story")).to_have_text(told)
    expect(page.locator("#side .next")).to_contain_text("Take it over and write to them.")
    page.go_back()
    expect(cases(page)).to_have_count(4)


def test_the_charts_work_with_the_keyboard_and_say_their_numbers(desk, sign_in):
    page = sign_in(desk)
    expect(cases(page)).to_have_count(4)  # Tab can only stop at a chart that is there
    page.get_by_role("group", name="Split the results by").get_by_role("button", name="Brand").focus()
    page.keyboard.press("Enter")
    for _ in range(3):  # City, Pincode, and then the chart as one stop
        page.keyboard.press("Tab")
    first = page.locator("#by-group [data-by]").first
    expect(first).to_be_focused()
    expect(page.get_by_role("tooltip")).to_contain_text("Cases2")
    page.locator("#dashboard").dispatch_event("scroll")  # as when Tab brings a chart into view
    expect(page.get_by_role("tooltip")).to_contain_text("Cases2")
    page.keyboard.press("ArrowDown")
    expect(page.locator("#by-group [data-by]").nth(1)).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.get_by_role("tooltip")).to_be_hidden()
    page.keyboard.press("Enter")
    expect(cases(page)).to_have_count(2)
    expect(page.locator("#by-group [data-by]").nth(1)).to_be_focused()  # also after the page was drawn again
    page.clock.run_for(5000)
    expect(page.locator("#by-group [data-by]").nth(1)).to_have_attribute("aria-pressed", "true")


def test_the_days_as_shares_and_every_chart_as_a_table(desk, sign_in):
    page = sign_in(desk)
    expect(page.locator("#by-day .axis")).to_have_text("01234")
    page.get_by_role("button", name="Share", exact=True).click()
    expect(page.locator("#by-day .axis")).to_contain_text("100%")
    for table in ("by-day", "replies", "times"):
        page.locator("details", has=page.locator(f"#{table}-table")).locator("summary").click()
        expect(page.locator(f"#{table}-table table")).to_be_visible()
    expect(page.locator("#replies-table tbody tr").first).to_have_text("Within 5 minutes375%")
    expect(page.locator("#stands-out")).to_be_hidden()  # four customers prove nothing


def test_another_view_forgets_the_picks_and_an_empty_one_says_so(desk, sign_in):
    page = sign_in(desk)
    page.locator("#day-legend").get_by_role("button", name="Delivered").click()
    page.get_by_role("button", name="Tests").click()
    expect(page.locator("#cases-list")).to_contain_text("No cases yet")
    expect(page.locator("#by-day")).to_contain_text("Nothing to draw yet.")
    expect(page.locator("#chips")).to_be_hidden()


def test_on_a_phone_a_click_brings_the_cases_into_view(desk, sign_in):
    page = sign_in(desk, width=390, height=844)
    expect(page.locator("#cases")).not_to_be_in_viewport()
    page.locator("#day-legend").get_by_role("button", name="Delivered").click()
    expect(cases(page)).to_have_count(1)
    expect(cases(page)).to_be_in_viewport()
    assert page.evaluate("document.querySelector('#dashboard').scrollWidth <= document.querySelector('#dashboard').clientWidth")


# -- the list -------------------------------------------------------------------------------

def test_searching_and_filtering_the_queue(desk, sign_in):
    page = sign_in(desk, place="#conversations")
    expect(rows(page)).to_have_count(4)
    page.locator("#search").fill("C1")
    expect(rows(page)).to_have_count(1)
    page.locator("#search").fill("98765 43210")  # all customers of the pretend TMS have this one
    expect(rows(page)).to_have_count(4)
    page.locator("#search").fill("98765 43211")
    expect(page.locator("#list")).to_contain_text("Nothing fits these filters")
    page.get_by_role("button", name="Clear the filters").click()
    expect(rows(page)).to_have_count(4)
    page.get_by_label("Reason", exact=True).select_option("COD_NOT_READY")
    expect(rows(page)).to_have_count(1)
    page.get_by_label("Language", exact=True).select_option("hi")
    expect(rows(page)).to_have_count(0)
    page.get_by_role("button", name="Clear filters", exact=True).click()
    page.locator("#brand").select_option("Plum")
    expect(rows(page)).to_have_count(2)


def test_a_phone_number_is_never_part_of_an_address(desk, sign_in):
    page = sign_in(desk, place="#conversations")
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    with page.expect_response(lambda answer: "search=phone" in answer.url):
        page.locator("#search").fill("+91 98765 43210")
    assert not [url for url in asked if "98765" in url]


def test_the_clock_of_a_case_runs_while_you_watch(desk, sign_in):
    page = sign_in(desk, place="#conversations")
    tag = row(page, "Plum").first.locator(".slip")
    expect(tag).to_have_text(re.compile(r"Urgent, (60|59) min left"))
    page.clock.run_for(20 * 60 * 1000)
    expect(tag).to_have_text(re.compile(r"Urgent, (40|39) min left"))
    page.clock.set_fixed_time(NOW.replace(hour=11, minute=5))
    page.clock.run_for(5000)
    expect(tag).to_have_text(re.compile("Late by 5 min"))


def test_giving_several_cases_to_a_colleague(desk, sign_in):
    desk.customer("E1", "I want to talk to a person")
    page = sign_in(desk, "anil", place="#conversations")
    page.get_by_role("button", name="Give several cases").click()
    for one in (row(page, "Plum").first, rows(page).nth(1)):
        one.click()
        expect(one).to_have_attribute("aria-pressed", "true")
    rows(page).nth(3).click()  # still with the agent
    expect(page.locator("#toast")).to_contain_text("Only cases that are with people")
    expect(page.locator("#many-count")).to_have_text("2 chosen")
    page.get_by_label("Give them to").select_option("ritu")
    page.get_by_role("button", name="Give", exact=True).click()
    expect(page.locator("#toast")).to_have_text("2 given to ritu.")
    assert {desk.service_owner(name) for name in ("C1", "E1")} == {"ritu"}


# -- one conversation ------------------------------------------------------------------------

def test_taking_over_writing_and_giving_it_back(desk, sign_in):
    page = sign_in(desk, "anil", place=f"#{desk.ids['C1']}")
    page.get_by_role("button", name="Take over").click()
    box = page.get_by_label("Message the customer")
    box.fill("Namaste, I am Anil. When are you at home?")
    box.press("Enter")
    expect(page.locator("#messages .bubble.person")).to_contain_text("I am Anil")
    page.get_by_role("button", name="Hand back").click()
    expect(page.locator("#talk .owner")).to_contain_text("The agent is handling this conversation")
    expect(page.locator("#side .route")).to_contain_text("Handed back to the agent")


def test_nobody_promises_money_by_accident(desk, sign_in):
    page = sign_in(desk, "anil", place=f"#{desk.ids['C1']}")
    page.get_by_role("button", name="Take over").click()
    box = page.get_by_label("Message the customer")
    box.fill("We give you a refund")
    box.press("Enter")
    expect(page.locator("#ask-title")).to_have_text("This mentions money off")
    page.locator("#ask").get_by_role("button", name="Cancel").click()
    expect(page.locator("#messages")).not_to_contain_text("refund")


def test_a_booking_by_the_desk_is_shown_once_the_tms_has_it(desk, sign_in):
    page = sign_in(desk, "anil", place=f"#{desk.ids['C1']}")
    page.get_by_role("button", name="Take over").click()
    page.get_by_label("Day and time").select_option("2026-12-22 evening")
    page.get_by_role("button", name="Book re-attempt").click()
    expect(page.locator("#toast")).to_contain_text("Re-attempt booked for")
    expect(page.locator("#side .changes")).to_contain_text("Confirmed by the TMS")
    expect(page.locator("#side")).to_contain_text("Booked is not delivered")
    assert desk.writes("C1") == ["REATTEMPT_SCHEDULED"]


def test_a_booking_that_the_tms_did_not_confirm_is_not_called_booked(desk, sign_in):
    page = sign_in(desk, "anil", place=f"#{desk.ids['C1']}")
    page.get_by_role("button", name="Take over").click()
    expect(page.get_by_role("button", name="Book re-attempt")).to_be_visible()
    desk.tms.faults = ["500"] * 40
    page.get_by_label("Day and time").select_option("2026-12-22 evening")
    page.get_by_role("button", name="Book re-attempt").click()
    expect(page.locator("#side .changes")).to_contain_text("Sent, not confirmed yet", timeout=30_000)
    expect(page.locator("#toast")).not_to_contain_text("Re-attempt booked")
    expect(page.locator("#side .facts").first).to_contain_text("Not booked")
    expect(page.locator("#side")).to_contain_text("Waiting for the TMS to confirm")


def test_a_viewer_can_look_and_change_nothing(desk, sign_in):
    page = sign_in(desk, "vera", place=f"#{desk.ids['C1']}")
    expect(page.locator("#talk h2")).to_be_visible()
    for name in ("Take over", "Something went wrong", "Give several cases to somebody", "Try as a customer", "Add note"):
        expect(page.get_by_role("button", name=name)).to_have_count(0) if name in ("Take over", "Something went wrong", "Add note") else expect(
            page.get_by_role("button", name=name)).to_be_hidden()


# -- the pilot's brake ----------------------------------------------------------------------------

def test_an_admin_pauses_the_agent_and_lets_it_go_on(desk, sign_in):
    page = sign_in(desk, "fatima", place="#system")
    page.get_by_role("button", name="Pause the agent").click()
    page.get_by_label("Why").fill("the TMS is being moved")
    page.get_by_role("button", name="Pause", exact=True).click()
    expect(page.locator("#paused")).to_contain_text("the TMS is being moved")
    assert desk.service_paused()
    page.get_by_role("button", name="Let the agent go on").click()
    page.get_by_role("button", name="Go on", exact=True).click()
    expect(page.locator("#paused")).to_be_hidden()
    assert not desk.service_paused()


def test_a_serious_incident_stops_the_agent_until_it_is_looked_into(desk, sign_in):
    page = sign_in(desk, "anil", place=f"#{desk.ids['B1']}")
    page.get_by_role("button", name="Something went wrong").click()
    page.get_by_label("What happened").select_option("wrong_booking")
    page.get_by_role("button", name="Report", exact=True).click()
    expect(page.locator("#paused")).to_contain_text("The agent is paused")
    admin = sign_in(desk, "fatima", place="#system")
    admin.get_by_role("button", name="Let the agent go on").click()
    admin.get_by_role("button", name="Go on", exact=True).click()
    expect(admin.locator("#toast")).to_contain_text("Look into each of them first")
    admin.get_by_role("button", name="Close", exact=True).first.click()
    admin.get_by_label("What you found out").fill("They wrote the wrong day. Corrected with them.")
    admin.get_by_role("button", name="Close it").click()
    expect(admin.locator("#pilot")).to_contain_text("Corrected with them")


def test_the_public_demo_login_cannot_pause_anything(desk, sign_in):
    page = sign_in(desk, "", place="#system")
    expect(page.locator("#pause")).to_be_disabled()


def test_signing_a_colleague_out_everywhere(desk, sign_in):
    anil, admin = sign_in(desk, "anil"), sign_in(desk, "fatima", place="#system")
    admin.get_by_role("button", name="Sign anil out everywhere").click()
    admin.locator("#ask-yes").click()
    expect(admin.locator("#toast")).to_have_text("anil is signed out everywhere.")
    anil.clock.run_for(5000)
    expect(anil.locator("#sign-in-error")).to_contain_text("Your session has ended")


# -- when things are slow, away or small -------------------------------------------------------------

def test_the_server_goes_away_and_comes_back(desk, sign_in):
    page = sign_in(desk)
    page.route("**/api/**", lambda route: route.abort())
    page.clock.run_for(5000)
    expect(page.locator("#lost")).to_contain_text("What you see is from")
    page.unroute("**/api/**")
    page.clock.run_for(5000)
    expect(page.locator("#lost")).to_be_hidden()


@pytest.mark.parametrize("place", ["#dashboard", "#conversations", "#brands", "#system"])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_on_a_phone_nothing_is_cut_off(desk, sign_in, place, theme):
    page = sign_in(desk, "fatima", place=place, width=390, height=844, color_scheme=theme)
    page.locator("main:not([hidden]) :text('Loading...')").first.wait_for(state="hidden")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert page.evaluate("document.documentElement.dataset.theme") == theme


def test_the_desk_works_on_a_phone(desk, sign_in):
    page = sign_in(desk, "anil", place="#conversations", width=390, height=844)
    row(page, "Plum").first.click()
    page.get_by_role("button", name="Take over").click()
    expect(page.get_by_label("Message the customer")).to_be_in_viewport()
    page.get_by_role("button", name="Shipment details").click()
    expect(page.get_by_role("button", name="Book re-attempt")).to_be_visible()
    page.get_by_role("button", name="Back to the list").click(force=True)
    expect(rows(page).first).to_be_visible()


def test_on_a_laptop_the_actions_open_beside_the_chat_and_escape_closes_them(desk, sign_in):
    page = sign_in(desk, "anil", place="#conversations", width=1280, height=800)
    row(page, "Plum").first.click()
    page.get_by_role("button", name="Take over").click()
    expect(page.get_by_role("button", name="Book re-attempt")).to_be_in_viewport()
    expect(page.get_by_role("button", name="Send", exact=True)).to_be_in_viewport()
    chat, details = page.locator("#talk").bounding_box(), page.locator("#side").bounding_box()
    assert details["x"] >= chat["x"] + chat["width"] - 1  # beside the chat, not over it
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Book re-attempt")).to_be_hidden()


def test_tab_passes_the_list_in_one_step_and_the_arrows_walk_through_it(desk, sign_in):
    page = sign_in(desk, "anil", place="#conversations")
    expect(page.locator("#list .row[tabindex='0']")).to_have_count(1)
    page.locator("#list .row[tabindex='0']").focus()
    page.keyboard.press("ArrowDown")
    assert page.evaluate("[...document.querySelectorAll('#list .row')].indexOf(document.activeElement)") == 1


def test_an_answer_that_cannot_be_read_does_not_empty_the_desk(desk, sign_in):
    page = sign_in(desk, "anil", place="#conversations")
    expect(row(page, "Plum").first).to_be_visible()
    before = rows(page).count()
    page.route("**/api/ops/conversations?**", lambda route: route.fulfill(status=200, body="<html>"))
    page.clock.run_for(5000)
    expect(page.locator("#lost")).to_be_visible()
    assert rows(page).count() == before > 0


def test_how_it_ended_is_what_happened_unless_a_person_says_otherwise(desk, sign_in):
    page = sign_in(desk, "anil", place="#conversations")
    row(page, "Plum").first.click()
    page.get_by_role("button", name="Take over").click()
    page.get_by_role("button", name="Book re-attempt").click()
    expect(page.locator("#side")).to_contain_text("Confirmed")
    expect(page.locator("#resolution")).to_have_value("booked")


# -- the pilot's list, its days, and consent --------------------------------------------------------

def test_the_pilot_shows_what_is_missing_and_what_each_day_brought(desk, sign_in):
    page = sign_in(desk, "fatima", place="#system")
    expect(page.locator("#needs-title")).to_contain_text("missing")
    page.locator("#needs-title").click()
    expect(page.locator("#needs")).to_contain_text("WhatsApp connected")
    today = page.locator("#day-table tbody tr").first
    expect(today).to_contain_text("Today")
    expect(today.locator("td")).to_have_text(["4", "4", "3", "2", "1", "0", "0", "1", "0", "0", "–", "–"])


def test_an_admin_records_who_agreed_and_a_wrong_number_is_named_as_such(desk, sign_in):
    page = sign_in(desk, "fatima", place="#system")
    page.get_by_role("button", name="Record consents").click()
    page.get_by_label("Mobile numbers, one on each line").fill("98765 43210\n12345")
    page.get_by_label("Where they agreed").fill("Checkout of Snitch")
    page.get_by_label("When", exact=True).fill("2026-12-20")
    page.get_by_role("button", name="Record", exact=True).click()
    expect(page.locator("#consent-count")).to_contain_text("1 person has agreed")
    expect(page.locator("#toast")).to_contain_text("1 could not be read")


def test_only_an_admin_sees_the_button_for_consents(desk, sign_in):
    page = sign_in(desk, "anil", place="#system")
    expect(page.locator("#consent-count")).to_contain_text("0 people")
    expect(page.locator("#consent-open")).to_be_hidden()
