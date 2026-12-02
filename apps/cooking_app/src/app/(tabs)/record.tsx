// Placeholder route behind the center tab; the tab press opens /capture instead.
import { Redirect } from "expo-router";
export default function Record() { return <Redirect href="/capture" />; }
