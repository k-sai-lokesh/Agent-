import { useNavigate, useParams } from "react-router";
import DatasetList from "../datasets/DatasetList";
import DatasetView from "../datasets/DatasetView";
import UploadPanel from "../datasets/UploadPanel";

export default function DatasetsPage() {
  const { datasetId } = useParams();
  const navigate = useNavigate();

  return (
    // The mesh stays faint here so tables remain easy to read.
    <main data-mesh-anchor="0.3" className="mt-4 grid items-start gap-3 lg:grid-cols-[20rem_1fr]">
      <h1 className="sr-only">Datasets</h1>
      <div className="grid gap-3">
        <UploadPanel onUploaded={(id) => navigate(`/datasets/${id}`)} />
        <DatasetList selected={datasetId} />
      </div>
      {datasetId ? (
        // key: switching datasets starts with fresh sheet and dialog state.
        <DatasetView key={datasetId} id={datasetId} onDeleted={() => navigate("/datasets")} />
      ) : (
        <p className="rounded-xl border border-slate-200 p-6 text-sm dark:border-indigo-400/20">
          Upload a file or choose a dataset to see its columns and first rows.
        </p>
      )}
    </main>
  );
}
