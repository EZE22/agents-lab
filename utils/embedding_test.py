from sentence_transformers import SentenceTransformer, util

MODEL_NAME = "BAAI/bge-small-en-v1.5"

model = SentenceTransformer(MODEL_NAME)

sentences = [
    "How do I reset my password?",
    "I forgot my login and need to change it.",
    "The quarterly sales report is due Friday.",
]

vectors = model.encode(sentences, normalize_embeddings=True)

print("Vector length:", len(vectors[0]))
print("Related pair:", float(util.cos_sim(vectors[0], vectors[1])))
print("Unrelated pair:", float(util.cos_sim(vectors[0], vectors[2])))