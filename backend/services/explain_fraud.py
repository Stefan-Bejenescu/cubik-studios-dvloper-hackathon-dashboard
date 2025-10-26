import shap
import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
import pandas as pd
import numpy as np

# Load NLP model once
tokenizer = AutoTokenizer.from_pretrained("google/flan-t5-small")
nlp_model = AutoModelForSeq2SeqLM.from_pretrained("google/flan-t5-small")

def explain_fraud(transaction: dict, model, feature_order=None):
    """
    Generate SHAP-based and NLP-interpreted explanation for a transaction.
    """

    try:
        # --- Step 1: Prepare input for SHAP ---
        df = pd.DataFrame([transaction])
        if feature_order:
            df = df[feature_order]

        explainer = shap.TreeExplainer(model)
        shap_values = explainer.shap_values(df)
        base_value = explainer.expected_value

        # --- Step 2: Rank feature importances (local explanation) ---
        abs_vals = np.abs(shap_values).flatten()
        top_indices = np.argsort(abs_vals)[::-1][:5]
        important_features = [
            (df.columns[i], shap_values[0][i], df.iloc[0, i]) for i in top_indices
        ]

        # --- Step 3: Build a simple text summary ---
        raw_summary = "; ".join(
            [
                f"{name}={val} (impact={impact:+.3f})"
                for name, impact, val in important_features
            ]
        )

        prompt = (
            f"Explain in plain English why a fraud detection model might flag "
            f"this transaction as fraudulent, based on these features: {raw_summary}. "
            f"Be concise but clear."
        )

        print("CRAZYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYYY")

        # --- Step 4: Generate NLP explanation ---
        inputs = tokenizer(prompt, return_tensors="pt", truncation=True)
        with torch.no_grad():
            outputs = nlp_model.generate(
                **inputs,
                max_new_tokens=100,
                temperature=0.7,
                do_sample=True
            )
        explanation = tokenizer.decode(outputs[0], skip_special_tokens=True)

        return {
            "shap_values": {df.columns[i]: float(shap_values[0][i]) for i in range(len(df.columns))},
            "top_features": important_features,
            "nlp_explanation": explanation
        }

    except Exception as e:
        print(f"[Explainability Error] {e}")
        return {"error": str(e)}
