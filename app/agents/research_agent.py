import json
import logging
from sqlalchemy.orm import Session
from app.claude_client.client import call_llm, call_search, extract_text_from_response
from app.claude_client.prompts import RESEARCH_AGENT_SYSTEM_PROMPT
from app.db.crud import save_research, log_agent_trace

logger = logging.getLogger(__name__)

SUBTOPIC_SYSTEM_PROMPT = (
    "You are a planning assistant that breaks a topic into three to five clear research subtopics "
    "and returns only a JSON list of strings, with no explanation or extra text."
)


def run_research_agent(topic: str, run_id: str, db: Session) -> list[dict]:
    # Step 1: break topic into subtopics
    subtopics = []
    try:
        subtopic_response = call_llm(
            system_prompt=SUBTOPIC_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"Topic: {topic}"}],
            reasoning_enabled=False,
        )
        raw = extract_text_from_response(subtopic_response)
        subtopics = json.loads(raw)
        if not isinstance(subtopics, list):
            raise ValueError("Expected a JSON list of subtopics")
    except Exception as e:
        logger.error(f"Failed to generate subtopics for topic '{topic}': {e}")
        return []

    # Step 2: collect search results for all subtopics before calling the LLM
    subtopic_searches: list[tuple[str, list]] = []
    for subtopic in subtopics:
        try:
            search_results = call_search(subtopic)
            subtopic_searches.append((subtopic, search_results))
        except Exception as e:
            logger.error(f"Search failed for subtopic '{subtopic}': {e}")

    if not subtopic_searches:
        logger.error("No search results retrieved for any subtopic; aborting.")
        return []

    # Step 3: single LLM call for all subtopics together
    sections = []
    for subtopic, search_results in subtopic_searches:
        sections.append(
            f"### Subtopic: {subtopic}\n"
            f"Search results:\n{json.dumps(search_results, indent=2)}"
        )

    user_message = (
        "\n\n".join(sections)
        + "\n\nReturn a JSON array with one object per subtopic in the order listed above. "
        "Each object must have exactly these fields:\n"
        '  "subtopic": string,\n'
        '  "facts": list of short factual strings,\n'
        '  "sources": list of URLs\n'
        "Return only valid JSON, no extra text."
    )

    try:
        llm_response = call_llm(
            system_prompt=RESEARCH_AGENT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message}],
            reasoning_enabled=False,
        )
        raw = extract_text_from_response(llm_response)
        parsed_array = json.loads(raw)
        if not isinstance(parsed_array, list):
            raise ValueError("Expected a JSON array from LLM")
    except Exception as e:
        logger.error(f"LLM summarisation failed: {e}")
        return []

    # Step 4: persist each result to DB
    research_results = []
    for item in parsed_array:
        subtopic = item.get("subtopic", "")
        facts = item.get("facts", [])
        sources = item.get("sources", [])
        try:
            save_research(db=db, run_id=run_id, subtopic=subtopic, facts=facts, sources=sources)
        except Exception as e:
            logger.error(f"DB save failed for subtopic '{subtopic}': {e}")
            continue
        research_results.append({"subtopic": subtopic, "facts": facts, "sources": sources})

    # Step 5: log agent trace
    try:
        log_agent_trace(
            db=db,
            run_id=run_id,
            agent_name="research_agent",
            step_index=1,
            input_summary=topic,
            output_summary=f"{len(research_results)} subtopics researched",
            tool_calls=[s["subtopic"] for s in research_results],
        )
    except Exception as e:
        logger.error(f"Failed to log agent trace: {e}")

    return research_results
