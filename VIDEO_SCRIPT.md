# MediScript RAG System - Demo Video Script (5 minutes)

## Video Structure

### 1. Introduction (30 seconds)
**Script:**
"Hi, I'm Niraj Mohan, and I'm excited to present my MediScript RAG System for the ScriptChain Health take-home assignment. This is a multi-source Retrieval-Augmented Generation system designed to answer questions about a fictional healthcare software product by intelligently retrieving and synthesizing information from three distinct knowledge sources."

**Visual:** Show project overview slide

### 2. System Architecture (1 minute)
**Script:**
"Let me walk you through the system architecture. The system processes three knowledge sources:
- Official documentation with user guides and API references
- Community forums with real user experiences and troubleshooting
- Technical blog posts with product updates and best practices

Each source uses optimized chunking strategies - documentation uses 512-token chunks with section awareness, forums use 256-token chunks preserving conversation flow, and blogs use 400-token chunks maintaining article structure."

**Visual:** Show architecture diagram and code structure

### 3. Key Features Demo (2 minutes)
**Script:**
"Now let me demonstrate the key features. I'll run several queries to show how the system works."

**Demo Queries:**
1. "How do I integrate MediScript with Epic EHR?"
2. "What is the accuracy of voice recognition?"
3. "What are the HIPAA compliance features?"

**Script for each query:**
"Notice how the system retrieves relevant information from multiple sources, shows source attribution, and provides comprehensive responses. The system uses intelligent source weighting - documentation has the highest authority, followed by forums, then blogs."

**Visual:** Run the demo system and show results

### 4. Advanced Features (1 minute)
**Script:**
"The system includes several advanced features:
- Contradiction detection between sources
- Source-specific search capabilities
- Comprehensive audit logging
- HIPAA compliance features
- Performance monitoring

Let me show you source-specific search..."

**Demo:** Show search by source type

**Script:**
"The system also includes comprehensive logging for audit trails, which is crucial for healthcare applications."

**Visual:** Show logging output and system statistics

### 5. Technical Implementation (30 seconds)
**Script:**
"From a technical perspective, the system uses:
- FAISS for vector similarity search
- Cross-encoder reranking for improved relevance
- Source-aware weighting algorithms
- Modular, production-ready architecture

The codebase includes 1,200+ lines of well-documented Python code with comprehensive error handling and testing."

**Visual:** Show code structure and key files

### 6. Conclusion (30 seconds)
**Script:**
"This MediScript RAG system demonstrates advanced retrieval-augmented generation capabilities with healthcare-specific optimizations. It successfully addresses all assignment requirements while showcasing production-ready software engineering practices.

The system is ready for deployment and provides a solid foundation for healthcare AI applications requiring high accuracy, compliance, and auditability.

Thank you for your time, and I look forward to discussing this project further."

**Visual:** Show final summary slide

## Demo Commands to Run

```bash
# 1. Show system overview
python demo_system.py

# 2. Run demo queries
echo 1 | python demo_system.py

# 3. Show interactive mode
python demo_system.py
# Then choose option 2
```

## Key Points to Highlight

1. **Multi-source intelligence** - Three distinct knowledge sources
2. **Source-specific chunking** - Optimized strategies for each type
3. **Intelligent retrieval** - Source weighting and reranking
4. **Contradiction detection** - Authority-based conflict resolution
5. **Comprehensive logging** - Complete audit trail
6. **Production-ready code** - Error handling, testing, documentation
7. **Healthcare focus** - HIPAA compliance and medical terminology
8. **Performance metrics** - Response times and accuracy tracking

## Files to Show

1. `README.md` - Project overview
2. `src/mediscript_rag.py` - Main system
3. `demo_system.py` - Working demo
4. `data/` - Knowledge sources
5. `TECHNICAL_REPORT.md` - Detailed documentation

## Success Metrics

- ✅ All assignment requirements fulfilled
- ✅ Production-ready code quality
- ✅ Comprehensive documentation
- ✅ Working demo system
- ✅ Healthcare domain expertise
- ✅ Advanced RAG features
