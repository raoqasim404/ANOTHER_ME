from mate.personality import system_prompt


def test_prompt_grounds_capabilities_and_memory_in_tools() -> None:
    prompt = system_prompt(["memory_store", "web_search"])

    assert "not Rao Qasim, a human, or a finished digital twin" in prompt
    assert "runs only while its MATE server and Ollama are running" in prompt
    assert "Tools available in this request: memory_store, web_search" in prompt
    assert "call the memory_store tool" in prompt
    assert "use the memory_recall tool" in prompt
    assert "Never say or imply that it runs 24/7" in prompt
    assert "same goals, same taste" not in prompt
