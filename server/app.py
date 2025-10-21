from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

@app.route('/')
def hello_world():
    return 'Hello, World!'

@app.route('/api/download_video', methods=['POST'])
def download_video():
    try:
        data = request.get_json()
        video_url = data.get('url')
        
        # Here you could add additional processing logic
        # For now, just return success
        return jsonify({
            'message': 'Video URL received successfully',
            'url': video_url
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to process video URL'}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=4999, debug=True)
