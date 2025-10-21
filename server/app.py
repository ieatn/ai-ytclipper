from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

@app.route('/')
def hello_world():
    return 'Hello, World!'

@app.route('/api/video', methods=['POST'])
def process_video():
    try:
        data = request.get_json()
        video_url = data.get('url')
        
        if not video_url:
            return jsonify({'error': 'No URL provided'}), 400
        
        # Here you could add additional processing logic
        # For now, just return success
        return jsonify({
            'message': 'Video URL received successfully',
            'url': video_url
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to process video URL'}), 500

@app.route('/api/generate-clips', methods=['POST'])
def generate_clips():
    try:
        data = request.get_json()
        video_url = data.get('url')
        
        if not video_url:
            return jsonify({'error': 'No URL provided'}), 400
        
        # Mock data - return 5 clips with "clipped" text
        clips = [
            {"text": "clipped", "id": 1},
            {"text": "clipped", "id": 2},
            {"text": "clipped", "id": 3},
            {"text": "clipped", "id": 4},
            {"text": "clipped", "id": 5}
        ]
        
        return jsonify({
            'clips': clips,
            'message': 'Clips generated successfully'
        }), 200
        
    except Exception as e:
        return jsonify({'error': 'Failed to generate clips'}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=4999, debug=True)
