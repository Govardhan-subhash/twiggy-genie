import json
import secrets

from app.api import chat as chat_api
from app.api.deps import get_current_user
from app.main import app
from app.models.user import User, UserProfile
from app.schemas.chat import ChatReplyResponse


def test_chat_stream_sends_incremental_reply_and_completion(
    client,
    db_session,
    monkeypatch,
):
    user = User(
        email=f"stream-{secrets.token_hex(5)}@test.local",
        password_hash="test",
        is_eval=True,
    )
    user.profile = UserProfile(
        name="Streaming Test",
        city="Bengaluru",
        diet="veg",
        allergens=[],
    )
    db_session.add(user)
    db_session.commit()

    async def fake_handle_chat_turn(**_kwargs):
        return ChatReplyResponse(
            session_id="SES-STREAM",
            reply="Here are a few lovely options.",
        )

    monkeypatch.setattr(chat_api, "handle_chat_turn", fake_handle_chat_turn)
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = client.post(
            "/api/chat/stream",
            json={"message": "Find lunch"},
            headers={"Authorization": "Bearer test-token"},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    frames = [frame for frame in response.text.split("\n\n") if frame.strip()]
    token_text = []
    completion = None
    for frame in frames:
        event = next(line[7:] for line in frame.splitlines() if line.startswith("event: "))
        data = json.loads(next(line[6:] for line in frame.splitlines() if line.startswith("data: ")))
        if event == "token":
            token_text.append(data["text"])
        elif event == "complete":
            completion = data

    assert "".join(token_text) == "Here are a few lovely options."
    assert completion is not None
    assert completion["reply"] == "Here are a few lovely options."
