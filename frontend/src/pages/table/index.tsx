import {
  createMemo,
  createSignal,
  createStore,
  For,
  Loading,
  Errored,
  Show,
} from "solid-js";
import { Location, Staff, Activity } from "../../types";
import "./table.css";

import EditActivity from "./editActivity";
import { useDataLayer, ServerData } from "../../datalayer";

//refactor the drag and drop logic into a DragDropManager class
class DragDropManager {
  private currentlyDragged: HTMLElement | null = null;
  private container: HTMLElement | null = null;
  setContainer(container: HTMLElement) {
    this.container = container;
    container.addEventListener("dragstart", (event) => {
      this.currentlyDragged = event.target as HTMLElement;
      this.currentlyDragged.classList.add("dragging");
    });
    container.addEventListener("dragend", (event) => {
      if (this.currentlyDragged) {
        this.currentlyDragged.classList.remove("dragging");
      }
      this.currentlyDragged = null;
      //console.log("Drag ended");
    });
    container.addEventListener("drop", (event) => {
      event.preventDefault();
      delete container.dataset.draggingType;
      if (this.currentlyDragged) {
        this.currentlyDragged.classList.remove("dragging");
      }
      //console.log("Drop occurred");
    });
  }
  dropzone(handlers: {
    onDragStart?: (draggedItem: HTMLElement, event: DragEvent) => void;
    onDragEnd?: (draggedItem: HTMLElement, event: DragEvent) => void;
    onDragEnter?: (draggedItem: HTMLElement, event: DragEvent) => void;
    onDragLeave?: (draggedItem: HTMLElement, event: DragEvent) => void;
    onDragover: (draggedItem: HTMLElement, event: DragEvent) => void;
    onDrop: (draggedItem: HTMLElement, event: DragEvent) => void;
  }) {
    return (el: HTMLElement) => {
      if (handlers.onDragStart)
        el.addEventListener("dragstart", (event) => {
          handlers.onDragStart?.(event.target as HTMLElement, event);
        });
      if (handlers.onDragEnd)
        el.addEventListener("dragend", (event) => {
          handlers.onDragEnd?.(event.target as HTMLElement, event);
        });
      if (handlers.onDragEnter)
        el.addEventListener("dragenter", (event) => {
          handlers.onDragEnter?.(this.currentlyDragged!, event);
        });
      if (handlers.onDragLeave)
        el.addEventListener("dragleave", (event) => {
          handlers.onDragLeave?.(this.currentlyDragged!, event);
        });
      if (handlers.onDragover)
        el.addEventListener("dragover", (event) => {
          handlers.onDragover(this.currentlyDragged!, event);
        });
      if (handlers.onDrop)
        el.addEventListener("drop", (event) => {
          handlers.onDrop(this.currentlyDragged!, event);
        });
    };
  }
}

async function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const ddManager = new DragDropManager();

const makeLocationCells = (activities: Record<string, Activity>) => {
  const cellMap: Record<string, Activity[]> = {};
  for (const activity of Object.values(activities).toSorted((a, b) =>
    a.activity_start.localeCompare(b.activity_start),
  )) {
    const date = activity.activity_start.slice(0, 10); // Extract the date part (YYYY-MM-DD)
    const key = `${date}--${activity.location_id ?? "null"}`;
    if (!cellMap[key]) {
      cellMap[key] = [];
    }
    cellMap[key].push(activity);
  }
  //console.log("Computed location cells:", cellMap);
  return cellMap;
};

const makeStaffCells = (activities: Record<string, Activity>) => {
  if (!activities) return {};
  const cellMap: Record<string, Activity[]> = {};
  for (const activity of Object.values(activities).toSorted((a, b) =>
    a.activity_start.localeCompare(b.activity_start),
  )) {
    const date = activity.activity_start.slice(0, 10); // Extract the date part (YYYY-MM-DD)
    if (!activity.assignments || activity.assignments.length === 0) {
      const key = `${date}--null`;
      if (!cellMap[key]) {
        cellMap[key] = [];
      }
      cellMap[key].push(activity);
    } else {
      for (const assn of activity.assignments) {
        const key = `${date}--${assn.staff_id}`;
        if (!cellMap[key]) {
          cellMap[key] = [];
        }
        cellMap[key].push(activity);
      }
    }
  }
  //console.log("Computed staff cells:", cellMap);
  return cellMap;
};

export interface TableProps {
  render_type: "location" | "staff";
  getRows: (serverData: ServerData) => Location[] | Staff[];
  getCells: (
    activities: Record<string, Activity>,
  ) => Record<string, Activity[]>;
  onDrop: (
    draggedElement: HTMLElement,
    dropTarget: HTMLElement,
    event: DragEvent,
    setActivitiesStore: (
      updater: (prev: Record<string, Activity & { ghost?: boolean }>) => void,
    ) => void,
  ) => Promise<void>;
}

function Table(props: TableProps) {
  const { data: serverData, refresh: refreshServerData } = useDataLayer();

  const [activities, setActivitiesStore] = createStore(
    () => serverData().activities,
    {},
  );

  const dateRange = createMemo<
    [Temporal.PlainDateTime, Temporal.PlainDateTime]
  >(
    (prev) => {
      //console.log("Previous date range:", prev);
      const data = serverData();
      let startDate: Temporal.PlainDateTime | null = prev?.[0] ?? null;
      let endDate: Temporal.PlainDateTime | null = prev?.[1] ?? null;
      for (const activity of Object.values(data.activities)) {
        const activityStart = Temporal.PlainDateTime.from(
          activity.activity_start,
        );
        const activityFinish = Temporal.PlainDateTime.from(
          activity.activity_finish,
        );
        if (
          !startDate ||
          Temporal.PlainDateTime.compare(activityStart, startDate) < 0
        ) {
          startDate = activityStart;
        }
        if (
          !endDate ||
          Temporal.PlainDateTime.compare(activityFinish, endDate) > 0
        ) {
          endDate = activityFinish;
        }
      }
      //console.log("Computed date range:", startDate, endDate);
      return [startDate!, endDate!];
    },
    {
      equals: (a, b) =>
        Temporal.PlainDateTime.compare(a[0], b[0]) === 0 &&
        Temporal.PlainDateTime.compare(a[1], b[1]) === 0,
    },
  );
  const dates = createMemo<Temporal.PlainDate[]>(() => {
    const [startDate, endDate] = dateRange();
    const dates = [startDate.toPlainDate()];
    let currentDate = startDate.toPlainDate();
    while (Temporal.PlainDate.compare(currentDate, endDate.toPlainDate()) < 0) {
      currentDate = currentDate.add({ days: 1 });
      dates.push(currentDate);
    }
    //console.log("Computed dates:", dates);
    return dates;
  });

  const rows = createMemo<Location[] | Staff[]>(() =>
    props.getRows(serverData()),
  );

  const cells = createMemo<Record<string, Activity[]>>(() =>
    props.getCells(activities),
  );
  let dragtype: "copy" | "move" = "move";

  const dropzone = ddManager.dropzone({
    onDragStart: (draggedElement, event) => {
      event.dataTransfer!.effectAllowed = "copyMove";
      if (event.ctrlKey) {
        //console.log("Ctrl key pressed, setting dropEffect to copy");
        event.dataTransfer!.dropEffect = "copy";
        dragtype = "copy";
      } else {
        //console.log("Ctrl key not pressed, setting dropEffect to move");
        event.dataTransfer!.dropEffect = "move";
        dragtype = "move";
      }
      //console.log("Drag started:", draggedElement, event);
    },
    onDragEnd: (draggedElement, event) => {
      const container = draggedElement.closest("table");
      container
        ?.querySelectorAll(".droptarget")
        .forEach((el) => el.classList.remove("droptarget"));
    },
    onDragEnter: (draggedElement, event) => {
      if (
        !(event.target as HTMLElement).matches(
          draggedElement.dataset.dropTargets ?? "",
        )
      )
        return;
      //console.log("Drag entered:", draggedElement, event);
      event.dataTransfer!.dropEffect = dragtype;
      (event.target as HTMLElement)
        .closest(draggedElement.dataset.dropTargets ?? "")
        ?.classList.add("droptarget");
    },
    onDragLeave: (draggedElement, event) => {
      if (
        !(event.target as HTMLElement).matches(
          draggedElement.dataset.dropTargets ?? ".unlikely-match",
        )
      )
        return;
      if ((event.target as HTMLElement).contains(event.relatedTarget as Node))
        // if dragging into a child element
        return;
      //console.log("Drag left:", draggedElement, event);
      (event.target as HTMLElement).classList.remove("droptarget");
    },
    onDrop: (draggedElement, event) => {
      const targetCell: HTMLElement | null = (
        event.target as HTMLElement
      ).closest(draggedElement.dataset.dropTargets!);
      if (!targetCell) return;
      props
        .onDrop?.(draggedElement, targetCell, event, setActivitiesStore)
        .finally(() =>
          document.startViewTransition?.(() => refreshServerData()),
        );
    },
    onDragover: (draggedElement, event) => {
      event.dataTransfer!.dropEffect = dragtype;

      if (
        (event.target as HTMLElement).closest(
          draggedElement.dataset.dropTargets,
        )
      ) {
        event.preventDefault();
      }
    },
  });
  const [editingActivity, setEditingActivity] = createSignal<string | null>(
    null,
  );
  const showEditWindow = (event: MouseEvent) => {
    const target = event.target as HTMLElement;
    const activity = target.closest(".activity");
    if (!activity) return;
    setEditingActivity(activity.dataset.activityId);
  };
  return (
    <div class="pywry-scroll-container">
      <Show when={editingActivity()} fallback={null} keyed>
        {(activity) => (
          <EditActivity
            activityId={activity}
            onClose={() => setEditingActivity(null)}
          />
        )}
      </Show>
      <Loading fallback={<div>Loading...</div>}>
        <Errored fallback={<div>Error loading data</div>}>
          <button onClick={() => refreshServerData()}>Refresh</button>
          <table
            id="table"
            tabindex="0"
            ref={(el) => {
              ddManager.setContainer(el);
              dropzone(el);
            }}
            onDblClick={showEditWindow}
          >
            <thead>
              <tr>
                <td></td>
                <For each={dates()}>
                  {(date) => <td class="column-header">{date.toString()}</td>}
                </For>
              </tr>
            </thead>
            <tbody>
              <For each={rows()}>
                {(row, row_idx) => (
                  <tr>
                    <td class="row-header">{row.name}</td>
                    <For each={dates().map((date) => date.toString())}>
                      {(date, col_idx) => (
                        <TableCell
                          activities={cells()[`${date}--${row.id}`] ?? []}
                          render_type={props.render_type}
                          columnIndex={col_idx()}
                          rowIndex={row_idx()}
                          row={row}
                          date={date}
                        />
                      )}
                    </For>
                  </tr>
                )}
              </For>
            </tbody>
          </table>
        </Errored>
      </Loading>
    </div>
  );
}

interface GhostActivity extends Activity {
  ghost?: boolean;
  placeholder?: boolean;
}

function TableCell(props: {
  activities: GhostActivity[];
  render_type: "location" | "staff";
  columnIndex: number;
  rowIndex: number;
  row: Location | Staff;
  date: string;
}) {
  const activities = createMemo<{
    activities: [GhostActivity, number][];
    tracks: string[];
  }>(() => {
    const cell_activities: [GhostActivity, number][] = [];
    const tracks = [];

    for (const activity of props.activities.toSorted((a, b) =>
      a.activity_start.localeCompare(b.activity_start),
    )) {
      let placed = false;
      for (let i = 0; i < tracks.length; i++) {
        if (activity.activity_start >= tracks[i]) {
          tracks[i] = activity.activity_finish;
          cell_activities.push([activity, i]);
          placed = true;
          break;
        }
      }
      if (!placed) {
        tracks.push(activity.activity_finish);
        cell_activities.push([activity, tracks.length - 1]);
      }
    }
    return { activities: cell_activities, tracks };
  });

  return (
    <td
      class="activity-cell table-cell"
      id={`cell--${props.date}--${props.row.id}`}
      data-col={props.columnIndex}
      data-row={props.rowIndex}
      data-row-id={props.row.id}
      data-row-name={props.row.name}
      data-col-id={props.date}
    >
      <div
        style={`position: relative; padding-top: ${activities().tracks.length * 5 + 5}px;width:100%;height:100%;`}
        class="cell-container"
      >
        <For
          each={activities().activities}
          keyed={([activity, track]) => activity}
        >
          {(activityAndTrack) => {
            if (props.render_type === "location") {
              return (
                <LocationActivity
                  activity={activityAndTrack()[0]}
                  track={activityAndTrack()[1]}
                />
              );
            } else if (props.render_type === "staff") {
              return (
                <PersonActivity
                  activity={activityAndTrack()[0]}
                  track={activityAndTrack()[1]}
                  row={props.row.id}
                />
              );
            } else {
              console.warn(`!Unknown render type ${props.render_type}`);
              return null;
            }
          }}
        </For>
      </div>
    </td>
  );
}

function TimelineBar(props: { activity: Activity; track: number }) {
  const coordinates = createMemo(() => {
    const start = parseInt(props.activity.activity_start.slice(11, 13));
    const end = parseInt(props.activity.activity_finish.slice(11, 13));
    const duration = end - start;
    return { start, duration };
  });
  return (
    <div
      class="timeline-bar"
      style={{
        position: "absolute",
        left: `${(coordinates().start / 24) * 100}%`,
        width: `${(coordinates().duration / 24) * 100}%`,
        top: `${props.track * 5}px`,
      }}
    ></div>
  );
}

function LocationActivity(props: { activity: Activity; track: number }) {
  //console.log("drawing activity");
  const { data: serverData } = useDataLayer();
  const staff = createMemo(() =>
    serverData().staff.reduce(
      (acc, s) => {
        acc[s.id ?? ""] = s;
        return acc;
      },
      {} as Record<string, Staff>,
    ),
  );
  const location = createMemo(
    () =>
      serverData().locations.find((l) => l.id === props.activity.location_id) ??
      null,
  );
  return (
    <div
      class={[
        "activity-wrapper",
        props.activity.status,
        { ghost: (props.activity as any).ghost },
      ]}
      data-activity-id={props.activity.id}
    >
      <TimelineBar activity={props.activity} track={props.track} />
      <div
        class={["activity deletable selectable", props.activity.status]}
        id={`act--${props.activity.id}`}
        data-draggable=".table-cell"
        data-activity-id={props.activity.id}
        data-dragtype="activity"
        draggable="true"
        data-drop-targets=".table-cell"
        style={{ "view-transition-name": `act--${props.activity.id}` }}
      >
        <div class="activity-name" title={props.activity.name}>
          {props.activity.name}
        </div>
        <div class="activity-time">{`${props.activity.activity_start.slice(11, 16)} - ${props.activity.activity_finish.slice(11, 16)}`}</div>
        <hr />
        <For each={props.activity.roles}>
          {(role) => (
            <div class="role">
              <div class="role-name">{role.name}</div>
            </div>
          )}
        </For>
        <For each={props.activity.assignments}>
          {(assignment) => (
            <div
              class={["assigned-staff", { clash: assignment.clash }]}
              data-draggable=".activity"
              data-dragtype="assignment"
              data-assignment-id={assignment.id}
              data-staff-id={assignment.staff_id}
              data-staff-name={
                staff()?.[assignment.staff_id]?.name ?? "<Unknown>"
              }
              draggable="true"
              data-drop-targets=".activity"
              style={{ "view-transition-name": `assn--${assignment.id}` }}
            >
              {staff()?.[assignment.staff_id]?.name ?? "<Unknown>"}
            </div>
          )}
        </For>
      </div>
    </div>
  );
}

function PersonActivity(props: {
  activity: Activity;
  track: number;
  row: string | null;
}) {
  const thisAssignment = createMemo(() =>
    props.activity.assignments.find((a) => a.staff_id === props.row),
  );
  const { data: serverData } = useDataLayer();
  const location = createMemo(
    () =>
      serverData().locations.find((l) => l.id === props.activity.location_id) ??
      null,
  );
  const staff = createMemo(() =>
    serverData().staff.reduce(
      (acc, s) => {
        acc[s.id ?? ""] = s;
        return acc;
      },
      {} as Record<string, Staff>,
    ),
  );
  return (
    <div
      class={["activity-wrapper", props.activity.status]}
      data-activity-id={props.activity.id}
    >
      <TimelineBar activity={props.activity} track={props.track} />
      <div
        class={[
          "activity deletable selectable",
          props.activity.status,
          { clash: !!thisAssignment()?.clash },
        ]}
        id={`act--${props.activity.id}`}
        data-draggable=".table-cell"
        data-activity-id={props.activity.id}
        data-staff-id={props.row}
        data-staff-name={props.row ?? ""}
        data-dragtype="activity"
        draggable="true"
        data-drop-targets={`.table-cell[data-col-id="${props.activity.activity_start.slice(0, 10)}"]`}
        style={{ "view-transition-name": `act--${props.activity.id}` }}
      >
        <div class="activity-name" title={props.activity.name}>
          {props.activity.name}
        </div>
        <div class="activity-location">
          {location()?.name ?? "<Unknown Location>"}
        </div>
        <div class="activity-time">{`${props.activity.activity_start.slice(11, 16)} - ${props.activity.activity_finish.slice(11, 16)}`}</div>
        <hr />
        <For each={props.activity.roles}>
          {(role) => (
            <div class="role">
              <div class="role-name">{role.name}</div>
            </div>
          )}
        </For>
        <For each={props.activity.assignments}>
          {(assignment) => (
            <Show when={assignment.staff_id != props.row}>
              <div
                class="assigned-staff"
                data-draggable=".activity"
                data-dragtype="assignment"
                data-assignment-id={assignment.id}
              >
                {staff()?.[assignment.staff_id]?.name ?? "<Unknown>"}
              </div>
            </Show>
          )}
        </For>
      </div>
    </div>
  );
}

const getLocationRows = (serverData: ServerData) => [
  ...serverData.locations,
  { id: null, name: "No location" },
];

const getStaffRows = (serverData: ServerData) => [
  ...serverData.staff,
  { id: null, name: "No staff" },
];

const onDropInLocationTable = (
  draggedElement: HTMLElement,
  targetCell: HTMLElement,
  event: DragEvent,
  setActivitiesStore: (
    updater: (prev: Record<string, Activity & { ghost?: boolean }>) => void,
  ) => void,
) => {
  if (draggedElement.dataset.dragtype == "activity") {
    const activityId = draggedElement.dataset.activityId;
    const rowId = targetCell.dataset.rowId;
    const colId = targetCell.dataset.colId;
    const suggestedActivityId = window.crypto.randomUUID();
    queueMicrotask(() => {
      setActivitiesStore((prev) => {
        let targetActivity: (Activity & { ghost?: boolean }) | undefined =
          prev[activityId!];
        if (!targetActivity) return;
        if (event.dataTransfer?.dropEffect == "copy") {
          targetActivity = { ...targetActivity }; // Create a shallow copy to avoid direct mutation
          targetActivity.id = suggestedActivityId; // Assign a new ID for the copied activity
          prev[suggestedActivityId] = targetActivity; // Add the copied activity to the store with the new ID
        }
        targetActivity.activity_start = `${colId}${targetActivity.activity_start.slice(10)}`; // Example of updating the activity's start date based on the new row
        targetActivity.location_id = rowId ?? null;
        targetActivity.ghost = true; // Example of setting a ghost property to indicate the activity has been moved
      });
    });

    return fetch("/api/table/updateLocation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        activity_id: activityId,
        location_id: rowId ?? null,
        start_date: colId,
        drop_effect: event.dataTransfer?.dropEffect ?? "",
        suggested_activity_id: suggestedActivityId,
      }),
    });
  }
  if (draggedElement.dataset.dragtype == "assignment") {
    let assignmentId = draggedElement.dataset.assignmentId!;
    const fromActivityId =
      draggedElement.closest(".activity")?.dataset.activityId;
    const toActivityId = targetCell.dataset.activityId;
    const staffId = draggedElement.dataset.staffId;
    const staffName = draggedElement.dataset.staffName;
    queueMicrotask(() => {
      setActivitiesStore((prev) => {
        const sourceActivity: (Activity & { ghost?: boolean }) | undefined =
          prev[fromActivityId!];
        if (!sourceActivity) return;
        if (event.dataTransfer?.dropEffect == "move") {
          sourceActivity.assignments = sourceActivity.assignments.filter(
            (assn) => assn.staff_id !== staffId,
          );
        } else if (event.dataTransfer?.dropEffect == "copy") {
          assignmentId = `copy-${assignmentId}`;
        }
        const destActivity: (Activity & { ghost?: boolean }) | undefined =
          prev[toActivityId!];
        if (!destActivity) return;
        destActivity.assignments.push({
          id: assignmentId,
          staff_id: staffId!,
        });
        destActivity.ghost = true; // Example of setting a ghost property to indicate the activity has been moved
        sourceActivity.ghost = true; // Example of setting a ghost property to indicate the activity has been moved
      });
    });
    return fetch("/api/table/updateAssignment", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        assignment_id: assignmentId,
        activity_id: toActivityId,
        drop_effect: event.dataTransfer?.dropEffect ?? "",
      }),
    }).then(() => wait(1000));
  }
};

const onDropInStaffTable = (
  draggedElement: HTMLElement,
  targetCell: HTMLElement,
  event: DragEvent,
  setActivitiesStore: (
    updater: (prev: Record<string, Activity & { ghost?: boolean }>) => void,
  ) => void,
) => {
  const activityId = draggedElement.dataset.activityId;
  const staffId = targetCell.dataset.rowId;
  const originalStaffId = draggedElement.dataset.staffId;
  const staffName = targetCell.dataset.rowName;
  const colId = targetCell.dataset.colId;

  queueMicrotask(() => {
    setActivitiesStore((prev) => {
      let targetActivity: (Activity & { ghost?: boolean }) | undefined =
        prev[activityId!];
      if (!targetActivity) return;
      // implement move as maybe a deletion before the copy, and a copy as an addition
      if (event.dataTransfer?.dropEffect == "move") {
        // If the drop effect is "move", we need to update the assignment to reflect the new staff member.
        // Implement as maybe a delete followed by maybe an addition
        targetActivity.assignments = targetActivity.assignments.filter(
          (assignment) => assignment.staff_id !== originalStaffId,
        );
      }
      if (staffId) {
        targetActivity.assignments.push({
          id: -1,
          staff_id: staffId!,
          clash: false,
        });
      }

      targetActivity.ghost = true; // Example of setting a ghost property to indicate the activity has been moved
    });
  });

  return fetch("/api/table/updateStaff", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      activity_id: activityId,
      staff_id: staffId ?? null,
      drop_effect: event.dataTransfer?.dropEffect ?? "",
      original_staff_id: originalStaffId,
    }),
  });
};

export function LocationTable() {
  return (
    <Table
      render_type="location"
      getRows={getLocationRows}
      getCells={makeLocationCells}
      onDrop={onDropInLocationTable}
    />
  );
}

export function StaffTable() {
  return (
    <Table
      render_type="staff"
      getRows={getStaffRows}
      getCells={makeStaffCells}
      onDrop={onDropInStaffTable}
    />
  );
}
