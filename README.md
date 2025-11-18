# 🎥 Video Inspection Conveyor Belt (VICB)

This project provides a full-stack solution for uploading and processing videos for logo detection and policy inspection, powered by Gemini Vision, Google Cloud Storage, and Flask + Next.js.

---

## 🚀 Features

- Upload and inspect videos for banned logos, banned characters, banned texts, mosaics, blurs, and parcel labels
- Gemini Vision API integration
- GCS video storage
- Secured Swagger UI with ID/password protection
- Frontend with Next.js + TailwindCSS

---


## 🧰 Prerequisites

- [Docker](https://www.docker.com/) [Optional] (if planning to deploy on your own)
- Node.js (if running frontend locally without Docker)
- Python 3.10+ (if running backend locally without Docker)

---

## ⬇️ Clone the Repository

```bash
git clone https://github.com/Darkboy17/video-inspection-conveyor-belt.git
cd video-inspection-conveyor-belt
```
---

## ⚙️ Run Backend Locally (without Docker)

```
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Set environment variables
export GOOGLE_APPLICATION_CREDENTIALS=../gcs-key.json
export GCS_BUCKET_NAME=video_inspection_conveyor_belt
export GEMINI_API_KEY=your_gemini_api_key
export SWAGGER_ID=your_id
export SWAGGER_PASS=your_secure_password

# Run the server
python -m app
```
---
## 🧪 Swagger Documentation

Visit: [http://localhost:7000/docs](http://localhost:7000/docs)  
🔐 Requires Swagger ID and Password (set via env vars)

---

## 🖼️ Run Frontend (Next.js)
```
cd frontend
npm install
npm run dev
```

>Make sure your `.env` file has the backend API URL:
```
NEXT_PUBLIC_API_URL=http://localhost:7000
```
---

## 🔧 Development Notes

-   CORS is configured for local frontend access.
    
-   Uploaded videos are stored in Google Cloud Storage.
    
-   Logs are printed for each policy check and detection.

---

# API Docs

This API enables uploading, inspecting, detecting logos, texts, characters, and converting video files using a Flask-RESTX backend.

## API Base URL

 [https://vicb-api.largent.org](https://vicb-api.largent.org)

### Swagger Docs
 [https://vicb-api.largent.org.api/docs](https://vicb-api.largent.org/api/docs)

---

## 📤 Upload Video

**Endpoint:** `/video/upload`  

**Method:** `POST`  

**Content-Type:** `multipart/form-data`

### Request

#### Form Data

| Field | Type | Required | Description                     |
|-------|------|----------|---------------------------------|
| file  | File | Yes      | Video file to upload and inspect |

### Responses

| Code | Description       |
|------|-------------------|
| 200  | Upload successful |
| 400  | Invalid file      |
| 500  | Server error      |


### Example `curl` Request

```
curl -X POST http://localhost:PORT_NUM/video/upload \
  -F "file=@/path/to/your/video.mp4"
```

---

## 🕵️ Logo Detection

**Endpoint:** `/video/logo-check`  
**Method:** `POST`  
**Content-Type:** `multipart/form-data`

### Request

#### Form Data

| Field   | Type | Required | Description                              |
|---------|------|----------|------------------------------------------|
| file    | File | Yes      | Video file to analyze for logos          |
| status  | Text | No       | Optional upload status sent via the form |

### Responses

| Code | Description            |
|------|------------------------|
| 200  | Logo detection completed |
| 400  | Invalid file           |
| 500  | Server error           |

### Example `curl` Request

```
curl -X POST http://localhost:PORT_NUM/video/logo-check \
  -F "file=@/path/to/your/video.mp4" \
  -F "status=initial"
```

---

## 🔁 Convert Video to MP4 (an optional utility endpoint)

**Endpoint:** `/video/convert`  
**Method:** `POST`  
**Content-Type:** `multipart/form-data`

### Request

#### Form Data

| Field | Type | Required | Description                   |
|-------|------|----------|-------------------------------|
| file  | File | Yes      | Video file to convert to MP4  |

### Responses

| Code | Description                  |
|------|------------------------------|
| 200  | Conversion successful (MP4)  |
| 400  | Invalid file                 |
| 500  | Conversion failed (ffmpeg error) |

### Example `curl` Request

```
curl -X POST http://localhost:PORT_NUM/video/convert \
  -F "file=@/path/to/your/video.avi" \
  --output converted_video.mp4
```

### Notes

- Returns converted video directly in response.
- Response headers include:
  - `Content-Type: video/mp4`
  - `Content-Disposition: inline`
  - `Access-Control-Allow-Origin: *`
  - 
- Useful for previewing videos unsupported on certain browsers like (Opera, Chrome, Firefox, etc) in the frontend.

---

## 📌 Developer

💡 Made by Kordor Pyrbot under Queenlive's supervision.
