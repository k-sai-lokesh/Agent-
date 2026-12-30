/** The agents, for the public landing page. Signed-in pages ask the API which ones exist. */
export const agents = [
  { name: "Supervisor", task: "Plans the work and picks the agents" },
  { name: "Data Engineer", task: "Loads and prepares datasets" },
  { name: "Data Quality", task: "Finds missing, duplicate and odd values" },
  { name: "Descriptive", task: "What happened?" },
  { name: "Diagnostic", task: "Why did it happen?" },
  { name: "Predictive", task: "What might happen next?" },
  { name: "Prescriptive", task: "What should we do?" },
  { name: "Visualization", task: "Draws charts from results" },
  { name: "Report", task: "Builds PDF and Excel reports" },
  { name: "Research", task: "Searches your documents" },
] as const;
