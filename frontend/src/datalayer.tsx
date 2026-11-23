import {
  Accessor,
  createContext,
  createSignal,
  refresh,
  useContext,
} from "solid-js";
import * as v from "valibot";
import { LocationSchema, StaffSchema, ActivitySchema } from "./types";

const ServerDataSchema = v.object({
  locations: v.array(LocationSchema),
  staff: v.array(StaffSchema),
  activities: v.record(v.string(), ActivitySchema),
});

export type ServerData = v.InferInput<typeof ServerDataSchema>;
export const DataLayerContext = createContext<{
  data: Accessor<ServerData>;
  refresh: () => void;
}>();

function getTableData(prev: ServerData | undefined): Promise<ServerData> {
  console.log("Previous server data:", prev);
  return fetch("/api/table/getTableData")
    .then((res) => res.json())
    .then((data) => v.safeParse(ServerDataSchema, data))
    .then((result) => {
      if (result.success) {
        return result.output;
      } else {
        console.error("Failed to parse server data:", result.issues);
        throw new Error("Failed to parse server data");
      }
    });
}

export function DataLayerProvider(props: { children: any }) {
  const [serverData, setServerData] = createSignal<ServerData>(getTableData);
  return (
    <DataLayerContext
      value={{ data: serverData, refresh: () => refresh(serverData) }}
    >
      {props.children}
    </DataLayerContext>
  );
}

export function useDataLayer() {
  return useContext(DataLayerContext);
}
