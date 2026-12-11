from modeldock.adapters import REGISTRY, descriptors
from modeldock.adapters.descriptions import DESCRIPTIONS, adapter_descriptions


def test_builtin_adapter_descriptions_cover_registry_and_explain_boundaries():
    assert set(DESCRIPTIONS) == set(REGISTRY) | {"template.local", "template.remote"}
    catalog = {entry["name"]: entry for entry in descriptors()}
    for entry in catalog.values():
        assert entry["description"].strip()
        assert entry["description_en"].strip()
        assert entry["description"] != entry["description_en"]
    assert "tones" in catalog["mock.tts"]["description_en"]
    assert "fixed sample transcript" in catalog["mock.asr"]["description_en"]
    assert "weights" in catalog["local.sensevoice.asr"]["description_en"]
    for name in ("template.local", "template.remote"):
        assert "unimplemented" in catalog[name]["description_en"]
        assert catalog[name]["implemented"] is False
    fallback = adapter_descriptions("custom.extension")
    assert "自定义" in fallback["description"]
    assert "Custom adapter" in fallback["description_en"]


async def test_adapter_api_exposes_bilingual_descriptions(system):
    client, _, _ = system
    response = await client.get("/api/v1/adapters")
    assert response.status_code == 200
    catalog = response.json()["data"]
    assert {entry["name"] for entry in catalog} == set(REGISTRY) | {"template.local", "template.remote"}
    assert all(entry["description"] and entry["description_en"] for entry in catalog)
