import type { DecisionExample } from "../../app/visual-decision";

// A curated preview, restricted to the exact immutable indexed source it describes.
// The renderer is data-driven; unknown revisions do not inherit this example.
export const HAQDAAR_REVISION = "f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f";
export const HAQDAAR_EXAMPLE: DecisionExample = {
  title: "What if a document photo needs retaking?",
  introduction:
    "A widow is applying for Haqdaar’s fictional support grant. Her other answers and documents are ready. Try changing the status of her death certificate photo before she submits.",
  screen: "Haqdaar · Review application",
  object: "Death certificate photo",
  action: "Submit example application",
  cases: [
    {
      id: "retake",
      choice: "Marked for retake",
      visual: "retake",
      outcome: "Submission stops",
      explanation:
        "Haqdaar asks her to take the photo again. The application is not submitted for processing.",
      source: {
        path: "backend/app/api/v1/cases.py",
        line: 730,
        label: "Open the photo-retake rule",
      },
    },
    {
      id: "ready",
      choice: "Not marked for retake",
      visual: "ready",
      outcome: "Submitted, not approved",
      explanation:
        "With the other requirements met, the application is marked Submitted and queued for processing. That is not a grant decision.",
      source: {
        path: "backend/app/api/v1/cases.py",
        line: 739,
        label: "Open the submit and processing code",
      },
    },
  ],
};
