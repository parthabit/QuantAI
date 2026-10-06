// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

/**
 * PredictionContract
 * -------------------
 * Optional, real Solidity version of the same rule implemented in
 * smart_contract.py (submit_and_verify). Use this file only if you want
 * to show an actual on-chain deployment for your report/viva.
 *
 * How to use it (no installation needed):
 *   1. Go to https://remix.ethereum.org in your browser.
 *   2. Create a new file called PredictionContract.sol and paste this in.
 *   3. Compile it (left sidebar -> Solidity Compiler -> Compile).
 *   4. Deploy it (left sidebar -> Deploy & Run -> Environment: "Remix VM",
 *      then click Deploy).
 *   5. Call verifyPrediction(...) with sample numbers and watch the
 *      PredictionVerified event fire, and predictions(id) store the result
 *      permanently on the simulated chain. Screenshot this for your report.
 *
 * This contract is intentionally simple (no external libraries) so it
 * compiles on Remix with zero configuration.
 */
contract PredictionContract {

    uint256 public constant MAX_ERROR_PCT_X100 = 500;   // 5.00% (scaled by 100)
    uint256 public constant MIN_REPUTATION_X1000 = 500; // 0.500 (scaled by 1000)

    struct Prediction {
        string stock;
        uint256 predictedX100;   // price * 100 (2 decimal places, no floats in Solidity)
        uint256 actualX100;
        uint256 reputationX1000; // reputation * 1000
        bool approved;
        uint256 timestamp;
    }

    Prediction[] public predictions;

    event PredictionVerified(
        uint256 indexed id,
        string stock,
        bool approved,
        uint256 errorPctX100
    );

    /// @notice Mirrors submit_and_verify() in smart_contract.py
    function verifyPrediction(
        string memory stock,
        uint256 predictedX100,
        uint256 actualX100,
        uint256 reputationX1000
    ) public returns (bool approved) {
        uint256 diff = predictedX100 > actualX100
            ? predictedX100 - actualX100
            : actualX100 - predictedX100;

        uint256 errorPctX100 = actualX100 == 0 ? 0 : (diff * 10000) / actualX100;

        approved = (errorPctX100 <= MAX_ERROR_PCT_X100) &&
                   (reputationX1000 >= MIN_REPUTATION_X1000);

        predictions.push(Prediction({
            stock: stock,
            predictedX100: predictedX100,
            actualX100: actualX100,
            reputationX1000: reputationX1000,
            approved: approved,
            timestamp: block.timestamp
        }));

        emit PredictionVerified(predictions.length - 1, stock, approved, errorPctX100);
        return approved;
    }

    function totalPredictions() public view returns (uint256) {
        return predictions.length;
    }
}
