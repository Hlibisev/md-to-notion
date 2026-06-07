from md_to_notion.notion.pages import extract_page_id, extract_page_title


def test_extract_page_id_from_notion_url_with_title():
    value = "https://www.notion.so/acme/My-Page-1429989fe8ac4effbc8f57f56486db54?pvs=4"
    assert extract_page_id(value) == "1429989f-e8ac-4eff-bc8f-57f56486db54"


def test_extract_page_id_from_hyphenated_id():
    value = "1429989f-e8ac-4eff-bc8f-57f56486db54"
    assert extract_page_id(value) == value


def test_extract_page_title_from_properties():
    page = {
        "properties": {
            "Name": {
                "type": "title",
                "title": [{"plain_text": "Lab Inbox"}],
            }
        }
    }
    assert extract_page_title(page) == "Lab Inbox"
