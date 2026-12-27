import Image from "next/image";
import usaSpending from "./landing/usaspending.png";
import styles from "./data-credits.module.css";

export const awardsSource = "https://www.usaspending.gov/";
export const noticesSource = "https://sam.gov/content/opportunities";

export function DataCredits({ className }: { className: string }) {
  return (
    <span className={`${styles.credits} ${className}`}>
      <span>Powered by</span>
      <a href={awardsSource} target="_blank" rel="noreferrer" title="Contract awards from USAspending.gov">
        <Image src={usaSpending} width={154} height={16} unoptimized alt="USAspending.gov" />
      </a>
      <span aria-hidden="true">+</span>
      <a href={noticesSource} target="_blank" rel="noreferrer" title="Contract opportunities from the SAM.gov API">
        <span><strong>SAM</strong>.gov</span>
      </a>
    </span>
  );
}
