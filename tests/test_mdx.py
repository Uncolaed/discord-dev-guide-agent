from pathlib import Path

import pytest

from ingest.mdx import clean

SAMPLE = """---
title: Build an Activity
description: Step-by-step.
sidebarTitle: Build
---

import {LinkButton} from '/snippets/linkbutton.jsx'
import {Card} from '/snippets/card.jsx'

# Build an Activity
Read the [overview](/developers/activities/overview) and the
[MDN docs](https://developer.mozilla.org/).

<Card title="What you need" icon="list">
- **Node.js**, latest
- **Vite**
</Card>

<Accordion title="Troubleshooting">
If the iframe is blocked, check the CSP header.
</Accordion>

![Tutorial hero](/images/activities/tutorial-hero.png)

## Step 0

Paste it as <your client id> here. Keep `<DISCORD_CLIENT_ID>` intact.

```js
const a = 1;


const b = <YourThing />;
```

### Deep
Text.
"""


@pytest.fixture(scope="module")
def doc():
    return clean(SAMPLE, "developers/activities/build.mdx")


def test_frontmatter_becomes_metadata(doc):
    assert doc.title == "Build an Activity"
    assert doc.description == "Step-by-step."
    assert doc.frontmatter["sidebarTitle"] == "Build"
    assert "---" not in doc.body
    assert "sidebarTitle" not in doc.body


def test_imports_removed(doc):
    assert "import {" not in doc.body
    assert "snippets/linkbutton" not in doc.body


def test_component_wrappers_removed_children_kept(doc):
    assert "<Card" not in doc.body and "</Card>" not in doc.body
    assert "<Accordion" not in doc.body
    assert "**Node.js**, latest" in doc.body
    assert "If the iframe is blocked, check the CSP header." in doc.body


def test_component_title_surfaced(doc):
    assert "**What you need**" in doc.body
    assert "**Troubleshooting**" in doc.body


def test_heading_not_glued_to_paragraph(doc):
    assert "## Step 0\n\nPaste it as" in doc.body
    assert "### Deep\n\nText." in doc.body


def test_code_fence_preserved_verbatim(doc):
    block = doc.body.split("```js\n", 1)[1].split("```", 1)[0]
    assert block == "const a = 1;\n\n\nconst b = <YourThing />;\n"


def test_inline_code_and_prose_angle_brackets_untouched(doc):
    assert "Paste it as <your client id> here." in doc.body
    assert "`<DISCORD_CLIENT_ID>`" in doc.body


def test_links_stripped_when_internal_kept_when_external(doc):
    assert "[overview](https://discord.com" not in doc.body
    assert "Read the overview and the" in doc.body
    assert "[MDN docs](https://developer.mozilla.org/)" in doc.body
    urls = {link["url"] for link in doc.links}
    assert "/developers/activities/overview" in urls
    assert "https://developer.mozilla.org/" in urls


def test_images_recorded_and_inlined(doc):
    assert "[image: Tutorial hero]" in doc.body
    assert doc.images == [{"alt": "Tutorial hero", "src": "/images/activities/tutorial-hero.png", "line": 23}]


def test_blank_line_flood_collapsed(doc):
    prose = doc.body.split("```js\n", 1)[0]
    assert "\n\n\n" not in prose


@pytest.mark.skipif(not (Path(__file__).parents[1] / "data/discord-api-docs").exists(), reason="corpus not cloned")
def test_real_linked_roles_keeps_env_vars_and_warning():
    from conftest import CORPUS

    path = CORPUS / "developers/tutorials/configuring-app-metadata-for-linked-roles.mdx"
    result = clean(path.read_text(encoding="utf-8"), "developers/tutorials/configuring-app-metadata-for-linked-roles.mdx")
    assert result.title == "Configuring App Metadata for Linked Roles"
    for var in ("DISCORD_TOKEN", "DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET", "DISCORD_REDIRECT_URI", "COOKIE_SECRET"):
        assert var in result.body
    assert "never check any credentials" in result.body
