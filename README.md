# SafeLanka AI 🇱🇰

### An AI-Powered Disaster Preparedness & Emergency Knowledge Assistant for Sri Lanka

SafeLanka AI is an AI-powered disaster preparedness and emergency knowledge assistant designed to help people in Sri Lanka access reliable, relevant, and easy-to-understand disaster safety information.

The project aims to make official disaster preparedness knowledge more accessible by using **Retrieval-Augmented Generation (RAG)**, multilingual text embeddings, and semantic search to retrieve relevant information from trusted disaster-related documents.

Instead of searching through lengthy PDF documents manually, users can ask questions in natural language and retrieve relevant information from the knowledge base.

---

## 🎯 Project Objectives

- Make official disaster preparedness information easier to access.
- Help people find relevant safety instructions during emergencies.
- Build a searchable knowledge base using trusted disaster-related documents.
- Use semantic search to understand the meaning behind user queries.
- Provide an extensible foundation for an AI-powered emergency assistant.

## 🚨 Problem Statement

Sri Lanka is vulnerable to several natural disasters and public health emergencies, including:

- Floods and heavy rainfall
- Landslides
- Cyclones and strong winds
- Tsunamis
- Lightning and extreme weather
- Dengue outbreaks and other public health emergencies

Important safety information is distributed across different government organizations and documents. Finding the correct information quickly can be difficult, especially during an emergency.

**SafeLanka AI aims to address this problem by bringing relevant disaster preparedness knowledge into one searchable platform.**

## 💡 Proposed Solution

SafeLanka AI uses a Retrieval-Augmented Generation (RAG) approach to process disaster-related PDF documents and retrieve relevant information based on user questions.

The system follows this workflow:

1. **Document Upload** – Upload official disaster preparedness PDF documents.
2. **Text Extraction** – Extract text and page information from PDF documents.
3. **Text Cleaning** – Clean and normalize extracted text.
4. **Text Chunking** – Divide documents into smaller sections while preserving page references.
5. **Embedding Generation** – Convert text chunks into numerical vectors using a multilingual embedding model.
6. **Vector Storage** – Store the embeddings and document metadata in Qdrant.
7. **Semantic Search** – Convert user questions into embeddings and retrieve relevant document chunks.
8. **AI Response Generation** – Use retrieved evidence to generate grounded answers in a future RAG generation stage.

## 🏗️ System Architecture

```text
                 USER
                   |
                   v
          React Frontend
                   |
                   v
            FastAPI Backend
                   |
          -------------------
          |                 |
          v                 v
    PDF Processing     User Query
          |                 |
          v                 v
    Text Extraction   Query Embedding
          |                 |
          v                 v
     Text Cleaning     Semantic Search
          |                 |
          v                 v
      Chunking         Qdrant Search
          |                 |
          v                 v
    Text Embeddings    Relevant Chunks
          |                 |
          v                 v
        Qdrant <------ Retrieved Evidence
                            |
                            v
                   Future RAG Generation
                            |
                            v
                      AI Response
```

## 🛠️ Technology Stack

| Category         | Technology                       |
| ---------------- | -------------------------------- |
| Frontend         | React, TypeScript, Vite          |
| Backend          | Python, FastAPI                  |
| Vector Database  | Qdrant                           |
| Embedding Model  | `intfloat/multilingual-e5-small` |
| PDF Processing   | PyMuPDF                          |
| Data Validation  | Pydantic                         |
| Testing          | Pytest                           |
| Containerization | Docker, Docker Compose           |
| Version Control  | Git, GitHub                      |

## ✨ Implemented Features

### 1. PDF Document Processing

- Upload PDF documents through the backend API.
- Validate file type and PDF signature.
- Enforce file size and page-count limits.
- Reject encrypted, corrupted, or text-empty PDFs.
- Extract text while preserving page numbers.
- Clean and normalize extracted text.
- Split extracted content into manageable chunks.

### 2. Multilingual Embeddings

- Generate document embeddings using `multilingual-e5-small`.
- Generate embeddings for user search queries.
- Use normalized embeddings for vector similarity search.
- Reuse the loaded embedding model to avoid unnecessary model loading.

### 3. Qdrant Vector Database Integration

- Create the knowledge collection automatically when required.
- Store document chunks as vector points.
- Preserve document metadata, including filename, document ID, chunk ID, and page number.
- Retrieve stored information using semantic similarity.

### 4. Semantic Search

- Search the knowledge base using natural-language questions.
- Retrieve the most relevant document chunks.
- Return source information and similarity scores.
- Support configurable result limits.

### 5. Duplicate Document Detection

- Generate a SHA-256 hash for uploaded PDF files.
- Check whether a document has already been uploaded.
- Reject duplicate uploads to reduce unnecessary processing and storage.

## 📂 Project Structure

```text
SafeLanka-AI/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── documents.py
│   │   │   └── search.py
│   │   │
│   │   ├── database/
│   │   │   └── qdrant_client.py
│   │   │
│   │   ├── services/
│   │   │   ├── pdf_service.py
│   │   │   ├── text_cleaner.py
│   │   │   ├── chunking_service.py
│   │   │   ├── embedding_service.py
│   │   │   └── vector_service.py
│   │   │
│   │   └── main.py
│   │
│   ├── tests/
│   │   ├── test_chunking.py
│   │   ├── test_embeddings.py
│   │   ├── test_search.py
│   │   └── test_documents_upload.py
│   │
│   ├── requirements.txt
│   └── pytest.ini
│
├── frontend/
│   ├── public/
│   ├── src/
│   ├── index.html
│   └── package.json
│
├── sample_documents/
├── docs/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

_Note: This structure describes the main project files; additional configuration and frontend files may also be present._

## ⚙️ Getting Started

Follow these instructions to run the project locally.

### Prerequisites

Make sure you have installed:

- Python 3.12
- Node.js and npm
- Docker Desktop
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/nethuli-dev/SafeLanka-AI.git

cd SafeLanka-AI
```

### 2. Configure Environment Variables

Create your local environment file using the example:

```bash
cp .env.example .env
```

Configure the required environment variables in `.env`.

Example:

```env
APP_NAME=SafeLanka AI
ENVIRONMENT=development
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
QDRANT_URL=http://localhost:6333
GEMINI_API_KEY=
```

Keep API keys and other secrets inside `.env`. Never commit your actual `.env` file to GitHub.

### 3. Start Qdrant

Make sure Docker Desktop is running.

From the project root:

```bash
docker compose up -d qdrant
```

Verify that the container is running:

```bash
docker compose ps
```

Qdrant dashboard:

http://localhost:6333/dashboard

Qdrant API:

http://localhost:6333

### 4. Set Up the Backend

Open a terminal and navigate to the backend directory:

```bash
cd backend
```

Create a Python virtual environment:

```bash
python3.12 -m venv venv312
```

Activate the environment:

```bash
source venv312/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the FastAPI server:

```bash
python -m uvicorn app.main:app --reload
```

Backend API:

http://127.0.0.1:8000

Interactive API documentation:

http://127.0.0.1:8000/docs

### 5. Set Up the Frontend

Open a separate terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Frontend application:

http://localhost:5173

## 🔌 API Endpoints

The backend currently provides the following main endpoints:

| Method | Endpoint                | Description                                         |
| ------ | ----------------------- | --------------------------------------------------- |
| GET    | `/`                     | Backend welcome endpoint                            |
| GET    | `/health`               | Health check                                        |
| POST   | `/api/documents/upload` | Upload and process a PDF document                   |
| POST   | `/api/search`           | Search the knowledge base using semantic similarity |

### Example: Upload a PDF

```http
POST /api/documents/upload
```

Upload a PDF document using the `multipart/form-data` request format.

The backend extracts and processes the document, generates embeddings, and stores the resulting vectors in Qdrant.

### Example: Semantic Search

```http
POST /api/search
```

Request body:

```json
{
  "query": "What should I do during heavy rain and flooding?",
  "top_k": 5
}
```

The endpoint returns relevant document chunks together with their source filenames, page numbers, document IDs, and similarity scores.

## 🧪 Testing

The backend uses Pytest for automated testing.

Navigate to the backend directory:

```bash
cd backend
```

Activate the virtual environment:

```bash
source venv312/bin/activate
```

Run the test suite:

```bash
python -m pytest tests/ -v
```

The tests cover areas including:

- PDF text chunking and page-number preservation.
- Document and query embedding generation.
- Semantic search behavior.
- Search request validation.
- PDF upload validation.
- Duplicate document detection.

## 🗺️ Development Roadmap

The project is being developed incrementally.

### Phase 1 – Project Foundation

- [x] Project structure and environment setup
- [x] FastAPI backend initialization
- [x] React and TypeScript frontend initialization
- [x] Qdrant Docker configuration

### Phase 2 – Knowledge Base and Semantic Search

- [x] PDF upload and validation
- [x] PDF text extraction
- [x] Text cleaning and chunking
- [x] Multilingual embedding generation
- [x] Qdrant vector storage
- [x] Semantic search API
- [x] Duplicate document detection

### Phase 3 – Retrieval-Augmented Generation

- [ ] Integrate an LLM for grounded answer generation
- [ ] Retrieve and format supporting evidence
- [ ] Generate answers with document citations
- [ ] Add evidence relevance and confidence handling

### Phase 4 – Frontend Integration

- [ ] Build the complete disaster-assistant interface
- [ ] Integrate frontend with backend APIs
- [ ] Implement interactive question-and-answer functionality
- [ ] Display source documents and page references

### Phase 5 – Advanced Capabilities

- [ ] Improve retrieval using hybrid search and reranking
- [ ] Add Sinhala, Tamil, and English response support
- [ ] Integrate verified disaster alerts and weather information
- [ ] Add district-based information filtering
- [ ] Improve evaluation and response reliability

### Phase 6 – Deployment and Documentation

- [ ] Dockerize the complete application
- [ ] Deploy the frontend and backend
- [ ] Configure production database services
- [ ] Complete technical documentation

## 🔐 Data Sources and Reliability

The project is intended to use trusted and official Sri Lankan information sources, such as:

- [Disaster Management Centre (DMC)](https://www.dmc.gov.lk/)
- [Disaster Risk Reduction in Sri Lanka](https://drr.dmc.gov.lk/)
- [Ministry of Health – Sri Lanka](https://www.health.gov.lk/)
- [Department of Meteorology – Sri Lanka](https://meteo.gov.lk/)
- [National Dengue Control Unit](https://www.dengue.health.gov.lk/)

The knowledge base should prioritize verified official publications and guidance.

**Important:** SafeLanka AI is an educational and preparedness-support project. It is not a replacement for official emergency alerts, emergency services, or professional medical advice. In an actual emergency, users should follow instructions from the relevant authorities.

## 🚀 Future Vision

The long-term goal is to develop SafeLanka AI into a reliable, accessible disaster preparedness assistant for Sri Lanka.

Potential future improvements include:

- Real-time disaster and weather alert integration.
- Sinhala, Tamil, and English conversational support.
- Location-aware disaster preparedness guidance.
- Improved evidence retrieval and source verification.
- Mobile-friendly and accessible user experiences.
- Voice-based emergency knowledge assistance.

## 👩‍💻 Author

**Nethuli Dhanapala**

AI Undergraduate | Aspiring AI Engineer

- GitHub: [@nethuli-dev](https://github.com/nethuli-dev)

## 📄 License

This project is currently under development. A license will be added when the project licensing is finalized.

---

**SafeLanka AI – Making disaster preparedness knowledge more accessible, one question at a time.** 🇱🇰
