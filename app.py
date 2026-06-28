import os
from flask import Flask, request, jsonify
from github import Github
from dotenv import load_dotenv
from reviewer import review_code_diff # Importing the brain function we wrote in Phase 2

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Initialize the GitHub client using your Personal Access Token
github_client = Github(os.getenv("GITHUB_TOKEN"))

@app.route("/webhook", methods=["POST"])
def github_webhook():
    """
    Listens for incoming webhooks from GitHub.
    Whenever a Pull Request is opened or updated, it reviews the diff.
    """
    # Get the JSON payload sent by GitHub
    data = request.json
    
    # We only care about "pull_request" events
    if "pull_request" in data:
        action = data.get("action")
        
        # Trigger review when a PR is opened, reopened, or new code is pushed (synchronize)
        if action in ["opened", "reopened", "synchronize"]:
            repo_name = data["repository"]["full_name"]
            pr_number = data["pull_request"]["number"]
            
            print(f"🤖 Received webhook for PR #{pr_number} on repo: {repo_name}")
            
            try:
                # 1. Fetch the repository and the specific pull request
                repo = github_client.get_repo(repo_name)
                pull_request = repo.get_pull(pr_number)
                
                # 2. Get the raw git diff text of the PR changes
                # PyGithub lets us fetch the files changed in the PR
                diff_files = pull_request.get_files()
                
                # Construct a combined diff string from all files changed
                full_diff = ""
                for file in diff_files:
                    full_diff += f"File: {file.filename}\n"
                    # file.patch contains the actual code changes (the diff text)
                    if file.patch:
                        full_diff += f"{file.patch}\n\n"
                
                if not full_diff.strip():
                    print("No code changes found to review.")
                    return jsonify({"status": "no changes to review"}), 200
                
                # 3. Send the diff to our Gemini reviewer brain
                print("🧠 Sending diff to Gemini...")
                review_feedback = review_code_diff(full_diff)
                
                # 4. Post the feedback as a comment on the Pull Request
                # create_issue_comment works because PRs are treated as Issues under the hood in GitHub's API
                pull_request.create_issue_comment(review_feedback)
                print(f"💬 Successfully posted code review comment to PR #{pr_number}!")
                
                return jsonify({"status": "success", "message": "Review posted"}), 200
                
            except Exception as e:
                print(f"❌ Error processing PR: {str(e)}")
                return jsonify({"status": "error", "message": str(e)}), 500

    # If it's a webhook event we don't care about (like a star or fork)
    return jsonify({"status": "ignored"}), 200

if __name__ == "__main__":
    # Get port from environment variable, default to 5000 if not found
    port = int(os.environ.get("PORT", 5000))
    # host="0.0.0.0" allows external webhooks to reach the Flask app
    app.run(host="0.0.0.0", port=port)