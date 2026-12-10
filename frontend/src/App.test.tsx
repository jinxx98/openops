import { render, screen } from "@testing-library/react";
import App from "./App";

test("renders the OpenOps application heading", () => {
  render(<App />);
  expect(screen.getByRole("heading", { level: 1, name: "OpenOps" })).toBeInTheDocument();
});
