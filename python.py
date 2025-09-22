import os
from google import genai
from google.genai import types

def generate(prompt: str):
    """
    Generates a response from the Gemini API for the given prompt.
    """
    # === Replace with your actual Gemini API key ===
    client = genai.Client(
        api_key="AIzaSyDoavSLxCsY5zuFpD73uLRg4ueowYGp9qI"
        
    )

    # Model for text chat
    model = "gemini-1.5-flash"

    # Prepare user message
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt)],
        ),
    ]

    # Stream and print the response
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=contents,
    ):
        if (
            chunk.candidates
            and chunk.candidates[0].content
            and chunk.candidates[0].content.parts
        ):
            print(chunk.text, end="", flush=True)
    print() # newline after response

if __name__ == "__main__":
    print("=== Gemini Chatbot ===")
    print("Type 'exit', 'quit', or 'bye' to stop.\n")
    while True:
        user_input = input("You: ")
        if user_input.lower() in ["exit", "quit", "bye"]:
            print("Bot: Goodbye 👋")
            break
        print("Bot:", end=" ")
        generate(user_input)
