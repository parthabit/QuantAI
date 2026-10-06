"""
comparison_models
-------------------
Standalone benchmark models used ONLY to compare against the project's
proposed model (Sentiment + Blockchain-Trust-Weighted Hybrid LSTM, found
in FINAL YEAR PROJ.py). Nothing here is imported by the main project -
these are separate, simple scripts you run afterwards to generate the
comparison Excel report.

    arima_model.py   -> classic statistical baseline (no learning, no features)
    lstm_model.py     -> plain single-feature LSTM (price only, no sentiment/trust)
    bilstm_model.py   -> plain single-feature Bidirectional LSTM (price only)
    run_comparison.py -> runs all three above + reads your proposed model's
                          latest saved metrics, then writes one combined
                          Excel report with a chart.
"""
