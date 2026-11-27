import sys

from groq import Groq
from datasets import Dataset
from langchain_qdrant import QdrantVectorStore
from dotenv import load_dotenv
from backend.exception.custom_exception import CustomException
from backend.utils.config_loader import load_config
import os

from backend.utils.model_loader import ModelLoader
from ragas import evaluate
from langchain_groq import ChatGroq
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import LangchainEmbeddingsWrapper
from langchain_community.embeddings import HuggingFaceBgeEmbeddings

from ragas.metrics import (
    AnswerCorrectness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
    Faithfulness,
)


questions = [
    "What is the difference between mutable and immutable objects in Python? Give two examples of each.",
    "How many spaces does the tutorial recommend per indentation level in Python?",
    "In the tutorial's example, what does args contain when print_args(1, 'two', 3) is called and the function signature is print_args(farg, *args)?",
    "What data structure does Python use to store the keyword arguments captured by **kwargs?",
    "What assignment is equivalent to applying @decorator_function to a function named decorated_function?",
    "Which exception does Python raise when executing 5 / 0, and how can you catch it?",
    "When does the finally block of a try statement run?",
    "What are two ways to create a generator in Python?",
    "What is the output of [x for x in (1, 2, 3) if x % 2 == 0], and why?",
    "How does the tutorial use Python's csv module to write a tab-separated file?",
]

ground_truths = [
    "Mutable objects can be changed in place, while immutable objects cannot be changed after creation. Lists and dictionaries are mutable. Integers and strings are immutable.",
    "Use four spaces for each indentation level.",
    "The first argument, 1, is assigned to farg. The remaining positional arguments are collected in args as the tuple ('two', 3).",
    "Python stores the captured keyword arguments in a dictionary whose keys are the argument names and whose values are the arguments passed.",
    "The equivalent assignment is decorated_function = decorator_function(decorated_function).",
    "Python raises ZeroDivisionError. Place the division inside a try block and handle it with an except ZeroDivisionError clause.",
    "The finally block runs when execution leaves the try statement, whether or not an exception was raised.",
    "You can create a generator by calling a function that uses yield or by using a generator expression such as (x + 1 for x in (1, 2, 3)).",
    "The output is [2] because 2 is the only value in the tuple that satisfies x % 2 == 0.",
    "Open the output file in text write mode, create a writer with csv.writer(out_file, delimiter='\\t'), and use writerow() to write each row.",
]


def generate_answer(question: str, context: str) -> str:
    """Generate an answer based on context."""
    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content.strip()


def format_docs(docs):
    context = " ".join([doc.page_content for doc in docs])
    return context


def load_qdrant_retrievar():
    try:
        config = load_config()
        embed_model = ModelLoader().load_embedding()
        vectorstore = QdrantVectorStore.from_existing_collection(
            embedding=embed_model,
            url=os.getenv("QDRANT_URL"),
            api_key=os.getenv("QDRANT_API_KEY"),
            collection_name="knowledge_assistant_new",
            timeout=120
        )
        top_k = config["retriever"]["top_k"]
        retriever = vectorstore.as_retriever(search_args={"k": top_k})
        return retriever

    except Exception as e:
        raise CustomException(f"failed to get retriever {str(e)}", sys)


def preperare_ragasdata(questions, ground_truths, retrievar):
    rows = []
    for question, ground_truth in zip(questions, ground_truths):
        print(f"processing: {question}")

        # retrieve relevant chunks
        retrived_chunks = retrievar.invoke(question)
        ragas_contexts = [doc.page_content for doc in retrived_chunks]
        context = format_docs(retrived_chunks)

        # generate answer
        answer = generate_answer(question, context)

        # stiore in format required by Ragas
        rows.append({
            "question": question,
            "contexts": ragas_contexts,
            "answer": answer,
            "ground_truth": ground_truth
        })

        evaluation_dataset = Dataset.from_list(rows)
    return evaluation_dataset


def run_ragas_evaluation(questions, ground_truths, retrievar):

    evaluation_dataset = preperare_ragasdata(
        questions, ground_truths, retrievar)
    ragas_llm = LangchainLLMWrapper(
        ChatGroq(
            model="openai/gpt-oss-120b",
            temperature=0.2,
            api_key=os.getenv("GROQ_API_KEY")
        )
    )

    ragas_emb = LangchainEmbeddingsWrapper(
        HuggingFaceBgeEmbeddings(model_name="BAAI/bge-small-en-v1.5")
    )

    scores = evaluate(
        evaluation_dataset,
        metrics=[
            AnswerCorrectness(),
            AnswerRelevancy(),
            Faithfulness(),
            ContextPrecision(),
            ContextRecall(),
        ],
        llm=ragas_llm,  # this acts like a judge
        embeddings=ragas_emb
    )
    return scores


if __name__ == "__main__":
    load_dotenv()  # to load env values
    groq_client = Groq()
    GROQ_MODEL = "openai/gpt-oss-20b"

    SYSTEM_PROMPT = """You are a helpful python assistant.
    Answer the user's question using ONLY the context provided below.
    If the context does not contain enough information, say so — do not make things up.
    Always cite the section name when referencing specific information."""

    retrievar = load_qdrant_retrievar()
    result = run_ragas_evaluation(questions, ground_truths, retrievar)
    print("RAGAS Evaluation REsults")
    print("="*60)
    print(result)

    # preperare_ragasdata(questions, ground_truths, retrievar)

    # ragas evalaution we ahave to do twp  evaluations
    # 1. retrieval evaluation
    # presission (2/5=)
    # output - how many chunks related to user question
    # recall ()
    # output - did our retrieval fetch all relevan chunks from vector db

    # 2. generation evaluation
    # answer correctness (comparing ground truth with llm answer , so we can measure how close the chatbt answer)
    # answer relevancy (is it chatbot answer addressing user asked question)
    # faithfulleness (control halluccenation) (is llm generated answer used our context or its own knowledge )
