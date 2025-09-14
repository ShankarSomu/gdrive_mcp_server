#!/usr/bin/env python3
"""
RAG (Retrieval-Augmented Generation) Processor
Adds semantic search capabilities to file processing
"""

import json
import logging
from typing import List, Dict, Any, Tuple
import hashlib

logger = logging.getLogger(__name__)

class RAGProcessor:
    """Add RAG capabilities for large document processing"""
    
    def __init__(self):
        self.chunk_cache = {}  # Simple in-memory cache
        
    def create_chunks_with_overlap(self, text: str, chunk_size: int = 4000, overlap: int = 200) -> List[Dict[str, Any]]:
        """Create overlapping chunks for better context preservation"""
        chunks = []
        start = 0
        chunk_id = 0
        
        while start < len(text):
            end = min(start + chunk_size, len(text))
            chunk_text = text[start:end]
            
            # Find sentence boundary for cleaner cuts
            if end < len(text):
                last_period = chunk_text.rfind('.')
                last_newline = chunk_text.rfind('\n')
                boundary = max(last_period, last_newline)
                if boundary > chunk_size * 0.8:  # Only if boundary is reasonable
                    end = start + boundary + 1
                    chunk_text = text[start:end]
            
            chunks.append({
                'id': chunk_id,
                'text': chunk_text.strip(),
                'start_char': start,
                'end_char': end,
                'size': len(chunk_text)
            })
            
            chunk_id += 1
            start = end - overlap  # Overlap for context
            
        return chunks
    
    def simple_keyword_search(self, chunks: List[Dict[str, Any]], query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Simple keyword-based search (fallback without vector embeddings)"""
        query_words = query.lower().split()
        scored_chunks = []
        
        for chunk in chunks:
            text_lower = chunk['text'].lower()
            score = 0
            
            # Count keyword matches
            for word in query_words:
                score += text_lower.count(word)
            
            # Boost score for exact phrase matches
            if query.lower() in text_lower:
                score += 10
            
            if score > 0:
                scored_chunks.append({
                    **chunk,
                    'relevance_score': score
                })
        
        # Sort by relevance and return top_k
        scored_chunks.sort(key=lambda x: x['relevance_score'], reverse=True)
        return scored_chunks[:top_k]
    
    def create_document_index(self, file_id: str, text: str) -> Dict[str, Any]:
        """Create searchable index for a document"""
        chunks = self.create_chunks_with_overlap(text)
        
        # Create document hash for caching
        doc_hash = hashlib.md5(text.encode()).hexdigest()
        
        index = {
            'file_id': file_id,
            'doc_hash': doc_hash,
            'total_chunks': len(chunks),
            'total_chars': len(text),
            'chunks': chunks,
            'created_at': str(hash(text))  # Simple timestamp alternative
        }
        
        # Cache the index
        self.chunk_cache[file_id] = index
        
        return index
    
    def search_document(self, file_id: str, query: str, top_k: int = 3) -> Dict[str, Any]:
        """Search within a specific document"""
        if file_id not in self.chunk_cache:
            return {'error': 'Document not indexed. Process document first.'}
        
        index = self.chunk_cache[file_id]
        relevant_chunks = self.simple_keyword_search(index['chunks'], query, top_k)
        
        return {
            'query': query,
            'file_id': file_id,
            'total_chunks_searched': index['total_chunks'],
            'relevant_chunks_found': len(relevant_chunks),
            'chunks': relevant_chunks
        }
    
    def get_contextual_chunk(self, file_id: str, chunk_id: int, context_size: int = 1) -> Dict[str, Any]:
        """Get a chunk with surrounding context"""
        if file_id not in self.chunk_cache:
            return {'error': 'Document not indexed'}
        
        chunks = self.chunk_cache[file_id]['chunks']
        
        if chunk_id >= len(chunks):
            return {'error': 'Chunk ID out of range'}
        
        # Get main chunk plus context
        start_idx = max(0, chunk_id - context_size)
        end_idx = min(len(chunks), chunk_id + context_size + 1)
        
        context_chunks = chunks[start_idx:end_idx]
        combined_text = '\n\n'.join([chunk['text'] for chunk in context_chunks])
        
        return {
            'main_chunk_id': chunk_id,
            'context_chunks': len(context_chunks),
            'combined_text': combined_text,
            'char_range': f"{context_chunks[0]['start_char']}-{context_chunks[-1]['end_char']}"
        }

# Usage example
"""
rag = RAGProcessor()

# Index a document
index = rag.create_document_index('file123', large_pdf_text)

# Search for specific content
results = rag.search_document('file123', 'budget allocation timeline')

# Get chunk with context
contextual = rag.get_contextual_chunk('file123', chunk_id=5, context_size=2)
"""