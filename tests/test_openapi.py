async def test_task_parameter_contract_is_available_to_api_consumers(system):
    client, _, _ = system
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    document = response.json()
    schemas = document["components"]["schemas"]
    variants = schemas["TaskInput"]["properties"]["parameters"]["anyOf"]
    contracts = {schemas[variant["$ref"].split("/")[-1]]["title"]: variant for variant in variants}
    assert set(contracts) == {"image", "tts", "asr", "pronunciation", "video", "subtitle"}
    for variant in contracts.values():
        parameters = schemas[variant["$ref"].split("/")[-1]]
        assert "model" not in parameters["properties"]
        assert "model" not in parameters["required"]
        assert parameters["additionalProperties"] is False
    assert schemas["ImageTaskParameters"]["properties"]["n"]["maximum"] == 4
    assert schemas["TtsTaskParameters"]["required"] == ["input"]
    assert schemas["AsrTaskParameters"]["required"] == ["file_id"]
    assert set(schemas["PronunciationTaskParameters"]["required"]) == {"file_id", "reference_text"}
    assert "PronunciationOutput" in schemas
    assert set(schemas["VideoTaskParameters"]["properties"]["operation"]["enum"]) == {
        "image_to_video",
        "start_end",
        "lip_sync",
        "upscale",
    }
    assert schemas["SubtitleTaskParameters"]["required"] == ["file_id"]
    # Publishing documentation must not relax the route's strict validation.
    rejected = await client.post(
        "/v1/tasks",
        json={"model": "mock-image", "capability": "image", "parameters": {"prompt": "x", "typo": 1}},
    )
    assert rejected.status_code == 422
    for path in (
        "/v1/tasks",
        "/v1/tasks/{task_id}",
        "/v1/tasks/{task_id}/cancel",
        "/v1/tasks/{task_id}/retry",
    ):
        assert path in document["paths"]
    speech_content = document["paths"]["/v1/audio/speech"]["post"]["responses"]["200"]["content"]
    assert set(speech_content) == {"audio/wav", "audio/mpeg"}
    assert speech_content["audio/wav"]["schema"]["format"] == "binary"
    transcription = document["paths"]["/v1/audio/transcriptions"]["post"]["responses"]["200"]["content"]
    assert {"application/json", "text/plain"} == set(transcription)
    assessment = document["paths"]["/v1/audio/pronunciation"]["post"]
    form = assessment["requestBody"]["content"]["multipart/form-data"]["schema"]
    fields = schemas[form["$ref"].split("/")[-1]]
    assert set(fields["required"]) == {"model", "reference_text", "file"}
    assert fields["properties"]["file"]["format"] == "binary"
    for contract in (fields, schemas["PronunciationTaskParameters"]):
        assert contract["properties"]["reference_text"]["maxLength"] == 200
        assert contract["properties"]["language"]["enum"] == ["zh", "en"]
        assert contract["properties"]["language"]["default"] == "zh"
    assert "phones" in schemas["PronunciationWord"]["properties"]
    response_schema = assessment["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema["$ref"] == "#/components/schemas/PronunciationOutput"
    download = document["paths"]["/v1/files/{file_id}/content"]["get"]["responses"]["200"]["content"]
    assert download["application/octet-stream"]["schema"]["format"] == "binary"
