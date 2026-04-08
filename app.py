from flask import Flask, redirect, request, session, jsonify, render_template
import requests
from config import *
from utils.github_api import list_repositories, get_repo_issues_prs, GitHubAPIError
from utils.groq_ai import summarize_with_groq, GroqAIError
from utils.gemini_ai import summarize_with_gemini, GeminiAIError

app = Flask(__name__)
app.secret_key = "supersecret"

# Step 1: Redirect to GitHub login
@app.route("/")
def home():
    return redirect(
        f"https://github.com/login/oauth/authorize?client_id={GITHUB_CLIENT_ID}"
    )

# Step 2: Callback
@app.route("/callback")
def callback():
    code = request.args.get("code")

    # Exchange code for access token
    token_res = requests.post(
        "https://github.com/login/oauth/access_token",
        headers={"Accept": "application/json"},
        data={
            "client_id": GITHUB_CLIENT_ID,
            "client_secret": GITHUB_CLIENT_SECRET,
            "code": code,
        },
    )

    access_token = token_res.json().get("access_token")
    session["token"] = access_token

    return redirect("/dashboard")

# Step 3: Fetch PRs & Issues
@app.route("/dashboard")
def dashboard():
    token = session.get("token")
    if not token:
        return redirect("/")
    return render_template("index.html")


@app.route("/api/repos")
def api_repos():
    token = session.get("token")
    try:
        repos = list_repositories(token)
    except GitHubAPIError as exc:
        return jsonify({"error": str(exc), "source": "github"}), exc.status_code
    return jsonify(repos)


@app.route("/api/repos/<owner>/<repo>/items")
def api_repo_items(owner, repo):
    token = session.get("token")
    try:
        data = get_repo_issues_prs(token, owner, repo)
    except GitHubAPIError as exc:
        return jsonify({"error": str(exc), "source": "github"}), exc.status_code
    return jsonify(data)


@app.route("/api/explain", methods=["POST"])
def api_explain():
    payload = request.get_json(silent=True) or {}
    title = payload.get("title")
    body = payload.get("body")
    item_type = payload.get("type")
    provider = payload.get("provider")

    if not isinstance(title, str) or not title.strip():
        return jsonify({"error": "Missing item title.", "source": "app"}), 400
    if not isinstance(body, str):
        body = ""
    if not isinstance(item_type, str) or item_type not in ("issue", "pr"):
        item_type = "item"
    if not isinstance(provider, str):
        provider = "auto"
    provider = provider.lower()
    if provider not in ("auto", "groq", "gemini"):
        provider = "auto"

    text = f"Type: {item_type.upper()}\n\n{body}"

    if provider == "groq":
        try:
            summary = summarize_with_groq(title, text)
            return jsonify({"title": title, "summary": summary, "provider": "groq"})
        except GroqAIError as exc:
            return jsonify({"error": str(exc), "source": "groq"}), exc.status_code

    if provider == "gemini":
        try:
            summary = summarize_with_gemini(title, text)
            return jsonify({"title": title, "summary": summary, "provider": "gemini"})
        except GeminiAIError as exc:
            return jsonify({"error": str(exc), "source": "gemini"}), exc.status_code

    # auto: try Groq first, then Gemini fallback
    try:
        summary = summarize_with_groq(title, text)
        return jsonify({"title": title, "summary": summary, "provider": "groq"})
    except GroqAIError as groq_exc:
        try:
            summary = summarize_with_gemini(title, text)
            return jsonify({"title": title, "summary": summary, "provider": "gemini"})
        except GeminiAIError as gemini_exc:
            return (
                jsonify(
                    {
                        "error": f"Groq failed: {groq_exc} | Gemini failed: {gemini_exc}",
                        "source": "ai",
                    }
                ),
                502,
            )

if __name__ == "__main__":
    app.run(debug=True)
