import Dashboard from "./dashboard/page";


/**
 * @returns JSX.Element
 * @description The main page of the application that renders the VideoUploader component.
 */
export default function Home() {


  // Returns the main page of the application
  // It includes the VideoUploader component for uploading and processing videos
  return (
    <>
      <main className="min-h-screen">
        <Dashboard />
      </main>
    </>
  );
}
