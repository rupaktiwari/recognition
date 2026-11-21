import xml.etree.ElementTree as ET

from recognition.catalog import ARXIV_NS, ATOM, paper_from_arxiv, paper_from_openalex


def test_openalex_work_maps_to_a_paper():
    paper = paper_from_openalex(
        {
            "id": "https://openalex.org/W4413917573",
            "display_name": "Low-Light Face Recognition for Mobile Robots",
            "publication_year": 2025,
            "doi": "https://doi.org/10.1109/example",
            "cited_by_count": 2,
            "authorships": [
                {"author": {"display_name": "Changwoo Baek"}},
                {"author": {"display_name": "Jou Won Song"}},
            ],
            "primary_location": {
                "landing_page_url": "https://doi.org/10.1109/example",
                "pdf_url": None,
                "source": {"display_name": "ITC-CSCC"},
            },
            "open_access": {"oa_url": None},
            "best_oa_location": {},
            "abstract_inverted_index": {"robots": [1], "Mobile": [0]},
        },
        "openalex: test",
    )
    assert paper is not None
    assert paper.catalog_id == "W4413917573"
    assert paper.authors == "Changwoo Baek; Jou Won Song"
    assert paper.published_on == "ITC-CSCC"
    assert paper.abstract == "Mobile robots"
    assert paper.citation_count == 2


def test_arxiv_entry_maps_to_a_paper():
    xml = f"""
    <entry xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
      <id>http://arxiv.org/abs/2401.00001v1</id>
      <title>Low light  faces</title>
      <summary>An abstract.</summary>
      <published>2024-01-02T00:00:00Z</published>
      <author><name>Ada Lovelace</name></author>
      <link title="pdf" href="http://arxiv.org/pdf/2401.00001v1"/>
      <arxiv:primary_category term="cs.CV"/>
      <arxiv:doi>10.0000/example</arxiv:doi>
    </entry>
    """
    entry = ET.fromstring(xml)
    assert ATOM and ARXIV_NS
    paper = paper_from_arxiv(entry, "arxiv: test")
    assert paper is not None
    assert paper.catalog_id == "arxiv:2401.00001v1"
    assert paper.publication_date == "2024-01-02"
    assert paper.published_on == "arXiv (cs.CV)"
    assert paper.pdf_link.endswith("2401.00001v1")
    assert paper.doi == "https://doi.org/10.0000/example"
