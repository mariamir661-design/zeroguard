from __future__ import annotations

from pathlib import Path

from docx import Document


DOCX_PATH = Path(r"C:\Users\AK\Desktop\ZeroGuard_AI_Research_Paper.docx")
BACKUP_PATH = DOCX_PATH.with_name(DOCX_PATH.stem + "_backup_before_claim_fixes.docx")


REPLACEMENTS = {
    "The paper introduces an Explainable AI (XAI) based Zero-Day Vulnerability Prediction Framework, leveraging static code analysis, AST-driven structural feature extraction, machine learning-driven risk modeling, XAI-based interpretability, and Generative AI-driven remediation generation to address these challenges.": "The paper introduces an Explainable AI (XAI) based Zero-Day Vulnerability Prediction Framework, leveraging static code analysis, AST-driven structural feature extraction, machine learning-driven risk modeling, XAI-based interpretability, template-based remediation, and optional Generative AI remediation integration to address these challenges.",
    "The framework is developed to extract code-level and structural attributes of software repositories based on Abstract Syntax Tree (AST) analysis and code metrics.": "The framework is developed to extract code-level and structural attributes from submitted source code and repositories using Python Abstract Syntax Tree (AST) analysis, static pattern detection, code metrics, and repository metadata extraction.",
    "To use Information Gain based feature selection to find the most relevant vulnerability indicators.": "To use mutual-information / Information Gain-style feature selection to find the most relevant vulnerability indicators.",
    "The system supports ingestion of large datasets such as CVE, SARD, GitHub, Kaggle, Devign, PrimeVul, and Big-Vul.": "The system supports ingestion-ready workflows for datasets such as CVE, SARD, GitHub, Kaggle, Devign, PrimeVul, and Big-Vul through normalized CSV/JSONL formats.",
    "The current prototype was validated using normalized sample datasets.": "The current prototype was validated using normalized sample datasets, while full large-scale external dataset training remains a planned evaluation step.",
    "The gathered code snippets are preprocessed by tokenization, normalization, AST parsing, and metadata extraction.": "The gathered code snippets are preprocessed by token-based representation, Python AST parsing, static feature extraction, normalization inside the ML pipeline, and metadata extraction.",
    "In the case of structural AST metrics, code embeddings, cyclomatic complexity, control flow characteristics, and dependency metadata are supported.": "Structural AST metrics, token/length indicators, cyclomatic complexity, control-flow characteristics, vulnerability-pattern counts, commit churn, and dependency metadata are supported.",
    "Information Gain is used to determine the most discriminative vulnerability indicators.": "Mutual-information / Information Gain-style feature selection is used to determine the most discriminative vulnerability indicators.",
    "The underlying engineering pipeline divides datasets into training and testing subsets using an 80:20 split ratio.": "The underlying engineering pipeline divides datasets into training and testing subsets using a 75:25 split ratio.",
    "Tokenizer tools are used to process the source code tokens.": "Token-based representation is used for sequence-oriented experiments such as BiLSTM, while the classical ML pipeline uses engineered numeric static-analysis features.",
    "Feature Scaling: Min-Max normalization is used for distance-based models.": "Feature Scaling: StandardScaler normalization is used in the scikit-learn pipeline before feature selection and model training.",
    "Synthetic Mutation: Common weakness patterns are inserted to create artificial vulnerable samples for robustness.": "Synthetic and Counterfactual Support: The prototype includes built-in representative samples and counterfactual transformations that show how risky code can be converted into safer alternatives; full mutation-based dataset augmentation is planned future work.",
    "The most informative features to make use of for vulnerability prediction are evaluated by Information Gain:": "The most informative features used for vulnerability prediction are evaluated using mutual-information / Information Gain-style scoring:",
    "Higher IG values signify that features have a greater contribution to the vulnerability prediction.": "Higher mutual-information / IG-style values signify that features have a greater contribution to vulnerability prediction.",
    "Selected top-ranked features after evaluations include AST depth, cyclomatic complexity, token embeddings, and internal structural features.": "Selected top-ranked features after evaluation include AST depth, cyclomatic complexity, token and length indicators, risk-pattern counts, and internal structural features.",
    "The prototype uses predefined hyperparameters for model comparison. GridSearchCV and k-fold validation are planned future enhancements.": "The prototype uses predefined hyperparameters for model comparison. GridSearchCV and k-fold validation are planned future enhancements.",
    "XGBoost\nlearning_rate=0.1, max_depth=8": "XGBoost\nn_estimators=120, learning_rate=0.08, max_depth=4",
    "BiLSTM\nhidden_units=128, epochs=30": "BiLSTM\nLSTM units=16, epochs=2",
    "CodeBERT (Prepared)\nlearning_rate=2e-5, batch_size=16": "CodeBERT (Prepared)\nweights required; fine-tuning not completed",
    "The engine maps these to verified natural language explanations, secure coding recommendations, and suggested patch templates.": "The engine maps these to natural language explanations, secure coding recommendations, and suggested patch templates.",
    "Model performance is generated through the /api/v1/ml/experiments endpoint after training on the selected dataset.": "Model performance is generated through the /api/v1/ml/experiments endpoint after training on the selected dataset or normalized sample dataset.",
    "It supports ingestion of SARD, GitHub, Kaggle, Devign, PrimeVul, and Big-Vul datasets.": "It supports normalized ingestion workflows for SARD, GitHub, Kaggle, Devign, PrimeVul, and Big-Vul-style datasets when those datasets are downloaded and converted into the expected CSV/JSONL format.",
    "The mean inference time per processed file remains highly optimized and under 5 seconds.": "In local prototype testing, scan responses completed within a few seconds for representative snippets and small files.",
    "The framework uses AST features and Information Gain selection to isolate discriminative indicators.": "The framework uses AST/static-analysis features and mutual-information / Information Gain-style selection to isolate discriminative indicators.",
    "The implementation provides template-based fixes alongside ready-to-use API hooks for live generative model fine-tuning.": "The implementation provides template-based fixes alongside API hooks for optional live generative remediation when external model credentials are configured.",
}


CELL_REPLACEMENTS = {
    "Token Embeddings": "Token / Sequence Representation",
    "Semantic code representation": "Token-based representation for sequence models; engineered numeric features for classical ML",
    "Number of anomalies found by internal rules": "Number of risky patterns found by internal static-analysis rules",
    "n_estimators=200, max_depth=20": "n_estimators=200, max_depth=20",
    "learning_rate=0.1, max_depth=8": "n_estimators=120, learning_rate=0.08, max_depth=4",
    "hidden_units=128, epochs=30": "LSTM units=16, epochs=2",
    "learning_rate=2e-5, batch_size=16": "weights required; fine-tuning not completed",
}


def replace_text(paragraph, old: str, new: str) -> bool:
    text = paragraph.text
    if old not in text:
        return False
    updated = text.replace(old, new)
    if paragraph.runs:
        paragraph.runs[0].text = updated
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(updated)
    return True


def main() -> None:
    if not BACKUP_PATH.exists():
        BACKUP_PATH.write_bytes(DOCX_PATH.read_bytes())

    doc = Document(DOCX_PATH)
    hits: dict[str, int] = {key: 0 for key in REPLACEMENTS}

    for paragraph in doc.paragraphs:
        for old, new in REPLACEMENTS.items():
            if replace_text(paragraph, old, new):
                hits[old] += 1

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    for old, new in CELL_REPLACEMENTS.items():
                        replace_text(paragraph, old, new)

    doc.save(DOCX_PATH)

    print(f"Updated: {DOCX_PATH}")
    print(f"Backup: {BACKUP_PATH}")
    missed = [old for old, count in hits.items() if count == 0]
    if missed:
        print("Paragraph replacements not found:")
        for item in missed:
            print(f"- {item[:120]}")


if __name__ == "__main__":
    main()
