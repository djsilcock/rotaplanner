import { Portal } from "@solidjs/web";
import { createSignal } from "solid-js";
import styles from "./dialog.module.css";
export default function Dialog(props: { title: string; children: any }) {
  const [x, setX] = createSignal(0);
  const [y, setY] = createSignal(0);
  const registerDragHandle = (element: HTMLElement) => {
    window.requestAnimationFrame(() => {
      const dragHandle = element.querySelector("div");
      const initialVWidth = window.innerWidth;
      const initialVHeight = window.innerHeight;
      const initialElementWidth = element.offsetWidth;
      const initialElementHeight = element.offsetHeight;
      const initialX = initialVWidth / 2;
      const initialY = initialVHeight / 2 - initialElementHeight / 2;
      console.log(element, initialElementWidth, initialElementHeight);
      setX(initialX);
      setY(initialY);

      dragHandle!.addEventListener("mousedown", (e) => {
        e.preventDefault();
        const onMouseMove = (e: MouseEvent) => {
          setX((x) => x + e.movementX);
          setY((y) => y + e.movementY);
        };
        const onMouseUp = () => {
          document.removeEventListener("mousemove", onMouseMove);
          document.removeEventListener("mouseup", onMouseUp);
        };
        document.addEventListener("mousemove", onMouseMove);
        document.addEventListener("mouseup", onMouseUp);
      });
    });
  };
  return (
    <Portal>
      <div
        class={styles.dialog}
        ref={registerDragHandle}
        style={{
          transform: `translate(${x()}px, ${y()}px)`,
          "padding-top": "0px",
        }}
      >
        <div class={styles.dialogHeader}>{props.title}</div>
        <div class={styles.dialogContent}>{props.children}</div>
      </div>
    </Portal>
  );
}
