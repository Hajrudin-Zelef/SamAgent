from flask import Flask, request, jsonify
from .main import run_agent

app = Flask(__name__)

@app.route('/chat', methods=['POST'])
def chat():
    msg = request.json.get('message', '')
    result = run_agent(msg)
    return jsonify({'response': result})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001)
